"""Télécharge les données OpenStreetMap utiles à la rando pour un département
et écrit data/<code>.js (chargé par index.html).

Usage : python outils/fetch_osm.py                 -> Hérault (FR-34)
        python outils/fetch_osm.py FR-11 FR-30      -> Aude, Gard, ...
        python outils/fetch_osm.py --only routes FR-34  -> ne met à jour qu'une partie
                (parties : points, zones, chiens, routes)
Codes Occitanie : FR-09 FR-11 FR-12 FR-30 FR-31 FR-32 FR-34 FR-46 FR-48 FR-65 FR-66 FR-81 FR-82
"""
import json, sys, time, subprocess, pathlib

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
UA = "rando-perso-map/0.1"

# Chaque couche : sélecteurs Overpass (dans la zone .a)
LAYERS = {
    "sommets": ['node["natural"~"^(peak|volcano)$"](area.a)', 'node["mountain_pass"="yes"](area.a)'],
    "bivouac": [
        'nwr["tourism"="wilderness_hut"](area.a)',
        'nwr["amenity"="shelter"](area.a)',
        'nwr["tourism"="camp_site"](area.a)',
        'nwr["bivouac"](area.a)',
    ],
    "eau": ['node["amenity"="drinking_water"](area.a)', 'node["natural"="spring"](area.a)'],
    "van": [
        'nwr["tourism"="caravan_site"](area.a)',
        'nwr["amenity"="sanitary_dump_station"](area.a)',
        'nwr["amenity"="parking"]["motorhome"~"^(yes|designated)$"](area.a)',
    ],
    "chiens": ['node["dog"](area.a)'],
}
ZONES = ['wr["leisure"="nature_reserve"](area.a)', 'wr["boundary"="protected_area"](area.a)', 'wr["boundary"="national_park"](area.a)']


def overpass(query):
    """Interroge Overpass via curl (plus robuste que urllib sous Windows), avec relances."""
    delay = 5
    for attempt in range(10):
        ep = ENDPOINTS[attempt % len(ENDPOINTS)]
        try:
            r = subprocess.run(["curl", "-s", "-m", "200", "-A", UA, ep, "--data-urlencode", "data=" + query],
                               capture_output=True, timeout=230)
            txt = r.stdout.decode("utf-8", "replace")
            if txt.lstrip().startswith("{") and '"remark": "runtime error' not in txt:
                return json.loads(txt)
            print(f"   {ep}: indisponible ({txt.strip()[:60]!r})", file=sys.stderr)
        except Exception as e:
            print(f"   {ep}: {e}", file=sys.stderr)
        time.sleep(delay)
        delay = min(delay * 2, 60)
    raise SystemExit("Overpass indisponible, reessaie plus tard.")


def area(code):
    return f'[out:json][timeout:180];area["ISO3166-2"="{code}"]->.a;'


def point(el):
    if "lat" in el:
        return el["lat"], el["lon"]
    c = el.get("center")
    return (c["lat"], c["lon"]) if c else (None, None)


KEEP = ["name", "ele", "natural", "mountain_pass", "tourism", "amenity", "shelter_type", "camp_site",
        "backcountry", "bivouac", "dog", "fee", "capacity", "motorhome", "caravans", "drinking_water",
        "toilets", "opening_hours", "website", "description", "access", "operator", "wikipedia", "drinkable",
        "water_point", "power_supply", "seasonal", "leisure", "highway", "route", "tents"]


EXCLU_ABRIS = {"public_transport", "sun_shelter", "pergola", "changing_rooms", "taxi", "bicycle_parking", "gazebo"}


def fetch_points(code, name, sels):
    q = area(code) + "(" + ";".join(sels) + ";);out center tags;"
    res = overpass(q)
    out = []
    for el in res["elements"]:
        lat, lon = point(el)
        if lat is None:
            continue
        t = {k: v for k, v in el.get("tags", {}).items() if k in KEEP}
        if t.get("shelter_type") in EXCLU_ABRIS:
            continue
        out.append({"id": f'{el["type"][0]}{el["id"]}', "lat": round(lat, 5), "lon": round(lon, 5), "t": t})
    print(f"  {name}: {len(out)}")
    return out


def simplify(coords, tol=0.0002):
    """Douglas-Peucker sommaire pour alléger les polygones."""
    if len(coords) < 4:
        return coords
    def d(p, a, b):
        (x, y), (x1, y1), (x2, y2) = p, a, b
        dx, dy = x2 - x1, y2 - y1
        if dx == dy == 0:
            return ((x - x1) ** 2 + (y - y1) ** 2) ** 0.5
        tt = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
        return ((x - x1 - tt * dx) ** 2 + (y - y1 - tt * dy) ** 2) ** 0.5
    stack, keep = [(0, len(coords) - 1)], {0, len(coords) - 1}
    while stack:
        s, e = stack.pop()
        best, idx = 0, None
        for i in range(s + 1, e):
            dd = d(coords[i], coords[s], coords[e])
            if dd > best:
                best, idx = dd, i
        if idx is not None and best > tol:
            keep.add(idx)
            stack += [(s, idx), (idx, e)]
    return [coords[i] for i in sorted(keep)]


def fetch_zones(code):
    q = area(code) + "(" + ";".join(ZONES) + ";);out geom;"
    res = overpass(q)
    out = []
    for el in res["elements"]:
        tags = el.get("tags", {})
        rings = []
        if el["type"] == "way" and "geometry" in el:
            rings.append(el["geometry"])
        for m in el.get("members", []):
            if m.get("role") in ("outer", "") and "geometry" in m:
                rings.append(m["geometry"])
        rings = [simplify([[round(p["lat"], 5), round(p["lon"], 5)] for p in r]) for r in rings]
        rings = [r for r in rings if len(r) >= 3]
        if not rings:
            continue
        t = {k: v for k, v in tags.items() if k in ("name", "leisure", "boundary", "protect_class",
                                                       "protection_title", "dog", "website", "operator", "designation")}
        out.append({"id": f'{el["type"][0]}{el["id"]}', "rings": rings, "t": t})
    print(f"  zones protégées: {len(out)}")
    return out


def ways_of(el):
    """Renvoie (lignes, polygones) d'un élément way/relation récupéré avec 'out geom'."""
    lines, polys = [], []
    def coords(g):
        return [[p["lat"], p["lon"]] for p in g if p]
    if el["type"] == "way" and "geometry" in el:
        c = coords(el["geometry"])
        (polys if len(c) > 3 and c[0] == c[-1] else lines).append(c)
    for m in el.get("members", []):
        if m.get("type") == "way" and "geometry" in m:
            c = coords(m["geometry"])
            if el.get("tags", {}).get("type") == "multipolygon":
                if m.get("role") in ("outer", ""):
                    polys.append(c)
            else:
                lines.append(c)
    return lines, polys


def rnd(c):
    return [[round(a, 5), round(b, 5)] for a, b in c]


DOG_KEEP = ("name", "dog", "leisure", "natural", "highway", "landuse", "amenity", "seasonal", "description", "access")


def fetch_dogs(code):
    """Zones et chemins où une règle chiens est renseignée (plages, parcs, sentiers...)."""
    q = area(code) + '(way["dog"](area.a);rel["dog"](area.a);wr["leisure"="dog_park"](area.a););out geom;'
    res = overpass(q)
    out = []
    for el in res["elements"]:
        t = {k: v for k, v in el.get("tags", {}).items() if k in DOG_KEEP}
        if t.get("leisure") == "dog_park" and "dog" not in t:
            t["dog"] = "designated"
        lines, polys = ways_of(el)
        # un chemin fermé (ex. tour de lac) reste une ligne s'il est tagué comme voie
        if "highway" in t and not t.get("area") == "yes":
            lines, polys = lines + polys, []
        lines = [rnd(simplify(c, 0.00005)) for c in lines if len(c) >= 2]
        polys = [rnd(simplify(c, 0.00005)) for c in polys if len(c) >= 3]
        if lines or polys:
            out.append({"id": f'{el["type"][0]}{el["id"]}', "lines": lines, "polys": polys, "t": t})
    print(f"  zones/chemins chiens: {len(out)}")
    return out


ROUTE_KEEP = ("name", "ref", "network", "distance", "osmc:symbol", "operator", "from", "to", "description",
              "website", "roundtrip", "route", "ascent", "descent", "symbol", "colour")


def fetch_routes(code):
    """Itinéraires balisés (GR, GRP, PR...) : relations route=hiking|foot."""
    q = area(code) + 'rel["route"~"^(hiking|foot)$"](area.a);out geom;'
    res = overpass(q)
    out = []
    for el in res["elements"]:
        lines, _ = ways_of(el)
        lines = [c for c in lines if len(c) >= 2]
        if not lines:
            continue
        km = 0.0
        for c in lines:
            for (a1, b1), (a2, b2) in zip(c, c[1:]):
                km += dist_m(a1, b1, a2, b2) / 1000
        t = {k: v for k, v in el.get("tags", {}).items() if k in ROUTE_KEEP}
        out.append({"id": f"r{el['id']}", "raw": lines, "km": round(km, 1), "t": t})
    print(f"  itinéraires: {len(out)}")
    return out


def dist_m(a1, b1, a2, b2):
    import math
    x = (b2 - b1) * math.cos(math.radians((a1 + a2) / 2)) * 111320
    y = (a2 - a1) * 110540
    return (x * x + y * y) ** 0.5


def link_routes(points, routes, radius=250):
    """Pour chaque sommet / col / abri : liste des itinéraires qui passent à moins de `radius` m."""
    cell = 0.005
    grid = {}
    for i, r in enumerate(routes):
        for c in r["raw"]:
            for lat, lon in c:
                grid.setdefault((int(lat / cell), int(lon / cell)), set()).add(i)
    n = 0
    for p in points:
        gi, gj = int(p["lat"] / cell), int(p["lon"] / cell)
        cand = set()
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                cand |= grid.get((gi + di, gj + dj), set())
        best = {}
        for i in cand:
            d = min(dist_m(p["lat"], p["lon"], a, b) for c in routes[i]["raw"] for a, b in c)
            if d <= radius:
                best[routes[i]["id"]] = round(d)
        if best:
            p["r"] = sorted(best, key=best.get)
            n += 1
    return n


def main():
    args = sys.argv[1:]
    only = None
    if "--only" in args:
        i = args.index("--only")
        only = set(args[i + 1].split(","))
        del args[i:i + 2]
    codes = args or ["FR-34"]
    root = pathlib.Path(__file__).resolve().parent.parent / "data"
    root.mkdir(exist_ok=True)
    want = lambda part: only is None or part in only
    for code in codes:
        print(code)
        f = root / f"{code}.js"
        data = {"code": code, "layers": {}, "zones": [], "dogs": [], "routes": []}
        if f.exists():
            txt = f.read_text(encoding="utf-8")
            data.update(json.loads(txt[txt.index("push(") + 5:txt.rindex(")")]))
        data["date"] = time.strftime("%Y-%m-%d")
        if want("points"):
            for name, sels in LAYERS.items():
                data["layers"][name] = fetch_points(code, name, sels)
                time.sleep(3)
        if want("chiens"):
            data["layers"]["chiens"] = fetch_points(code, "chiens (points)", LAYERS["chiens"])
            data["dogs"] = fetch_dogs(code)
        if want("zones"):
            data["zones"] = fetch_zones(code)
        if want("routes") or want("points"):
            routes = fetch_routes(code) if want("routes") or not data.get("routes") else None
            if routes is not None:
                pts = [p for k in ("sommets", "bivouac") for p in data["layers"].get(k, [])]
                for p in pts:
                    p.pop("r", None)
                print(f"  points reliés à un itinéraire: {link_routes(pts, routes)}")
                for r in routes:
                    r["lines"] = [rnd(simplify(c, 0.00015)) for c in r.pop("raw")]
                data["routes"] = routes
        js = "window.RANDO_DATA=window.RANDO_DATA||[];window.RANDO_DATA.push(" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ");\n"
        f.write_text(js, encoding="utf-8")
        print(f"  -> data/{code}.js ({len(js)//1024} Ko)")


if __name__ == "__main__":
    main()
