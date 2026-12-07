"""Télécharge les données OpenStreetMap utiles à la rando pour un département
et écrit data/<code>.js (chargé par index.html).

Usage : python outils/fetch_osm.py                 -> Hérault (FR-34)
        python outils/fetch_osm.py FR-11 FR-30      -> Aude, Gard, ...
        python outils/fetch_osm.py --only routes FR-34  -> ne met à jour qu'une partie
                (parties : points, zones, chiens, routes, parkings ; l'analyse est toujours refaite)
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
import os
OFFSET = int(os.environ.get("OVERPASS_OFFSET", "0"))  # serveur essayé en premier (pour répartir plusieurs téléchargements)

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
    for attempt in range(24):
        ep = ENDPOINTS[(attempt + OFFSET) % len(ENDPOINTS)]
        try:
            r = subprocess.run(["curl", "-s", "-m", "330", "-A", UA, ep, "--data-urlencode", "data=" + query],
                               capture_output=True, timeout=360)
            txt = r.stdout.decode("utf-8", "replace")
            if txt.lstrip().startswith("{") and '"remark": "runtime error' not in txt:
                return json.loads(txt)
            print(f"   {ep}: indisponible ({txt.strip()[:60]!r})", file=sys.stderr)
        except Exception as e:
            print(f"   {ep}: {e}", file=sys.stderr)
        time.sleep(delay)
        delay = min(delay * 2, 120)
    raise SystemExit("Overpass indisponible, reessaie plus tard.")


def area(code):
    return f'[out:json][timeout:300];area["ISO3166-2"="{code}"]->.a;'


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


PARK_KEEP = ("name", "fee", "maxheight", "capacity", "access", "parking", "surface", "motorhome", "opening_hours", "maxstay")


def fetch_parkings(code):
    """Parkings publics (on garde ensuite ceux proches d'un itinéraire = départs de rando)."""
    q = area(code) + 'nwr["amenity"="parking"](area.a);out center tags;'
    res = overpass(q)
    out = []
    for el in res["elements"]:
        t = el.get("tags", {})
        if t.get("access") in ("private", "customers", "no", "permit", "delivery") or \
           t.get("parking") in ("underground", "multi-storey", "rooftop", "garage_boxes", "carports") or \
           t.get("motorhome") == "no":
            continue
        lat, lon = point(el)
        if lat is None:
            continue
        out.append({"id": f'{el["type"][0]}{el["id"]}', "lat": round(lat, 5), "lon": round(lon, 5),
                    "t": {k: v for k, v in t.items() if k in PARK_KEEP}})
    print(f"  parkings publics: {len(out)}")
    return out


class SegIndex:
    """Index en grille des segments d'un ensemble de lignes, pour les recherches de proximité."""
    def __init__(self, items, cell=0.01):
        self.cell, self.g = cell, {}
        for key, lines in items:
            for c in lines:
                for a, b in zip(c, c[1:] if len(c) > 1 else c):
                    for i in range(int(min(a[0], b[0]) / cell) - 1, int(max(a[0], b[0]) / cell) + 2):
                        for j in range(int(min(a[1], b[1]) / cell) - 1, int(max(a[1], b[1]) / cell) + 2):
                            self.g.setdefault((i, j), []).append((key, a, b))

    def near(self, lat, lon, radius):
        """{clé: distance mini} pour les lignes à moins de radius m (radius < ~900 m)."""
        res = {}
        for key, a, b in self.g.get((int(lat / self.cell), int(lon / self.cell)), []):
            d = seg_dist(lat, lon, a, b)
            if d <= radius and d < res.get(key, 1e9):
                res[key] = d
        return res


def seg_dist(lat, lon, a, b):
    import math
    k, K = math.cos(math.radians(lat)) * 111320, 110540
    ax, ay, bx, by = (a[1] - lon) * k, (a[0] - lat) * K, (b[1] - lon) * k, (b[0] - lat) * K
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = max(0, min(1, -(ax * dx + ay * dy) / L2)) if L2 else 0
    return math.hypot(ax + t * dx, ay + t * dy)


def in_poly(lat, lon, ring):
    inside = False
    for (a1, b1), (a2, b2) in zip(ring, ring[1:] + ring[:1]):
        if (a1 > lat) != (a2 > lat) and lon < (b2 - b1) * (lat - a1) / (a2 - a1) + b1:
            inside = not inside
    return inside


def is_reserve(z):
    t = z["t"]
    return t.get("leisure") == "nature_reserve" or "serve naturelle" in (t.get("protection_title", "") + t.get("name", ""))


def analyse(data):
    """Croise les couches : chiens sur les itinéraires, réserves, parkings au départ des itinéraires."""
    routes = data.get("routes", [])
    if not routes:
        return
    ridx = SegIndex([(r["id"], r["lines"]) for r in routes])
    reserves = [z for z in data.get("zones", []) if is_reserve(z)]

    # 1. chiens : un itinéraire qui emprunte un sentier interdit / en laisse, ou traverse une réserve
    dog_lines = [(d["t"].get("dog"), l) for d in data.get("dogs", []) for l in d["lines"]]
    dog_polys = [(d["t"].get("dog"), pg) for d in data.get("dogs", []) for pg in d["polys"]]
    for r in routes:
        r.pop("dog", None)
        pts = [p for c in r["lines"] for p in c]
        flags = set()
        local = SegIndex([(0, r["lines"])], cell=0.01)
        for rule, l in dog_lines:
            if rule not in ("no", "leashed"):
                continue
            hits = sum(1 for la, lo in l if local.near(la, lo, 20))
            if hits >= 2 or (hits and len(l) <= 2):
                flags.add(rule)
        bb = lambda ring: (min(a for a, _ in ring), max(a for a, _ in ring), min(b for _, b in ring), max(b for _, b in ring))
        for rule, ring in dog_polys:
            if rule not in ("no", "leashed"):
                continue
            a1, a2, b1, b2 = bb(ring)
            if any(a1 <= la <= a2 and b1 <= lo <= b2 and in_poly(la, lo, ring) for la, lo in pts):
                flags.add(rule)
        for z in reserves:
            for ring in z["rings"]:
                a1, a2, b1, b2 = bb(ring)
                if any(a1 <= la <= a2 and b1 <= lo <= b2 and in_poly(la, lo, ring) for la, lo in pts):
                    flags.add("reserve")
        if flags:
            r["dog"] = "no" if "no" in flags else "reserve" if "reserve" in flags else "leashed"
    print(f"  itinéraires avec restriction chiens: {sum(1 for r in routes if r.get('dog'))}")

    # 2. parkings au départ d'un itinéraire (à moins de 300 m)
    parks = []
    for pk in data.get("parkings_all", []):
        near = ridx.near(pk["lat"], pk["lon"], 300)
        if near:
            pk["r"] = sorted(near, key=near.get)[:6]
            parks.append(pk)
    data["layers"]["parkings"] = parks
    print(f"  parkings au départ d'un itinéraire: {len(parks)}")

    # 3. pour chaque sommet / col : réserve ? meilleurs parkings reliés par un itinéraire qui y passe
    byroute = {}
    for pk in parks:
        for rid in pk["r"]:
            byroute.setdefault(rid, []).append(pk)
    for p in data["layers"].get("sommets", []):
        p.pop("pk", None); p.pop("res", None)
        if any(in_poly(p["lat"], p["lon"], ring) for z in reserves for ring in z["rings"]):
            p["res"] = 1
        best = {}
        for rid in p.get("r", []):
            for pk in byroute.get(rid, []):
                d = dist_m(p["lat"], p["lon"], pk["lat"], pk["lon"])
                if d <= 8000 and d < best.get(pk["id"], (1e9,))[0]:
                    best[pk["id"]] = (d, rid)
        if best:
            p["pk"] = [[k, round(v[0]), v[1]] for k, v in sorted(best.items(), key=lambda kv: kv[1][0])[:3]]
    print(f"  sommets/cols avec parking relié: {sum(1 for p in data['layers'].get('sommets', []) if p.get('pk'))}")


NOMS = {"FR-09": "Ariège", "FR-11": "Aude", "FR-12": "Aveyron", "FR-30": "Gard", "FR-31": "Haute-Garonne",
        "FR-32": "Gers", "FR-34": "Hérault", "FR-46": "Lot", "FR-48": "Lozère", "FR-65": "Hautes-Pyrénées",
        "FR-66": "Pyrénées-Orientales", "FR-81": "Tarn", "FR-82": "Tarn-et-Garonne"}


def build_index(root):
    """data/index.js : liste des départements disponibles (nom, emprise, taille) pour le chargement à la demande."""
    out = []
    for f in sorted(root.glob("FR-*.js")):
        txt = f.read_text(encoding="utf-8")
        d = json.loads(txt[txt.index("push(") + 5:txt.rindex(")")])
        pts = [(p["lat"], p["lon"]) for arr in d["layers"].values() for p in arr]
        if not pts:
            continue
        lats, lons = [a for a, _ in pts], [b for _, b in pts]
        out.append({"code": d["code"], "name": NOMS.get(d["code"], d["code"]), "kb": len(txt) // 1024,
                    "bbox": [round(min(lats), 3), round(min(lons), 3), round(max(lats), 3), round(max(lons), 3)]})
    (root / "index.js").write_text("window.RANDO_INDEX=" + json.dumps(out, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"index : {len(out)} départements")


def main():
    args = sys.argv[1:]
    only = None
    if "--only" in args:
        i = args.index("--only")
        only = set(args[i + 1].split(","))
        del args[i:i + 2]
    if args == ["--index"]:
        return build_index(pathlib.Path(__file__).resolve().parent.parent / "data")
    codes = args or ["FR-34"]
    root = pathlib.Path(__file__).resolve().parent.parent / "data"
    root.mkdir(exist_ok=True)
    want = lambda part: only is None or part in only
    failed = []
    for code in codes:
      try:
        print(code, flush=True)
        f = root / f"{code}.js"
        data = {"code": code, "layers": {}, "zones": [], "dogs": [], "routes": []}
        if f.exists():
            txt = f.read_text(encoding="utf-8")
            data.update(json.loads(txt[txt.index("push(") + 5:txt.rindex(")")]))
        data["date"] = time.strftime("%Y-%m-%d")
        pf = root / f"{code}.parkings.json"
        if pf.exists():
            data["parkings_all"] = json.loads(pf.read_text(encoding="utf-8"))
        if want("points"):
            for name, sels in LAYERS.items():
                data["layers"][name] = fetch_points(code, name, sels)
                time.sleep(3)
        if want("chiens"):
            data["layers"]["chiens"] = fetch_points(code, "chiens (points)", LAYERS["chiens"])
            data["dogs"] = fetch_dogs(code)
        if want("zones"):
            data["zones"] = fetch_zones(code)
        if want("parkings"):
            data["parkings_all"] = fetch_parkings(code)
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
        analyse(data)
        full = data.pop("parkings_all", None)
        if full is not None:   # gardé à part pour pouvoir relancer l'analyse sans tout retélécharger
            (root / f"{code}.parkings.json").write_text(json.dumps(full, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        js = "window.RANDO_DATA=window.RANDO_DATA||[];window.RANDO_DATA.push(" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ");\n"
        f.write_text(js, encoding="utf-8")
        print(f"  -> data/{code}.js ({len(js)//1024} Ko)", flush=True)
      except SystemExit as e:
        print(f"  ÉCHEC {code} : {e} (relancer plus tard)", flush=True)
        failed.append(code)
    build_index(root)
    if failed:
        print("Départements à relancer :", " ".join(failed))


if __name__ == "__main__":
    main()
