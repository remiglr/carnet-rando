/* Préparer la sortie : profil d'altitude + temps de marche, météo, tracé de parcours.
   Services gratuits sans clé : IGN Géoplateforme (altitude), Open-Meteo (météo), BRouter (itinéraire piéton). */
(() => {
  const C = window.carnet, map = C.map, esc = C.esc, dm = C.dm;
  const panel = document.getElementById('panel'), body = document.getElementById('pBody');
  const open = html => { body.innerHTML = html; panel.hidden = false; };
  const close = () => { panel.hidden = true; body.innerHTML = ''; cursor.remove(); stopDraw(); };
  document.getElementById('pClose').addEventListener('click', close);
  const cursor = L.circleMarker([0, 0], { radius: 7, color: '#fff', weight: 3, fillColor: '#c8372d', fillOpacity: 1, interactive: false });
  const fmtKm = k => (Math.round(k * 10) / 10).toString().replace('.', ',') + ' km';

  /* ---------- Temps de marche (méthode DIN 33466, utilisée par les clubs alpins) ---------- */
  function walkTime(km, up, down) {
    const h = km / 4, v = up / 300 + down / 500;
    const t = Math.max(h, v) + Math.min(h, v) / 2;
    const H = Math.floor(t), M = Math.round((t - H) * 60 / 5) * 5;
    return M === 60 ? `${H + 1} h` : H ? `${H} h${M ? ' ' + String(M).padStart(2, '0') : ''}` : `${M} min`;
  }

  /* ---------- Mettre bout à bout les morceaux d'un itinéraire ---------- */
  function chain(lines) {
    const segs = lines.filter(l => l.length > 1).map(l => l.slice());
    if (!segs.length) return [];
    let out = segs.shift();
    while (segs.length) {
      const end = out[out.length - 1];
      let best = 0, bd = Infinity, rev = false;
      segs.forEach((s, i) => {
        const a = dm(end[0], end[1], s[0][0], s[0][1]), b = dm(end[0], end[1], s[s.length - 1][0], s[s.length - 1][1]);
        if (a < bd) { bd = a; best = i; rev = false; }
        if (b < bd) { bd = b; best = i; rev = true; }
      });
      const s = segs.splice(best, 1)[0];
      out = out.concat(rev ? s.reverse() : s);
    }
    return out;
  }
  const lengthKm = pts => pts.reduce((a, p, i) => i ? a + dm(pts[i - 1][0], pts[i - 1][1], p[0], p[1]) / 1000 : 0, 0);

  /* ---------- Altitudes IGN le long d'une ligne ---------- */
  async function ignProfile(pts) {
    const km = lengthKm(pts);
    let v = pts;
    if (v.length > 180) { const step = v.length / 180; v = Array.from({ length: 180 }, (_, i) => pts[Math.floor(i * step)]).concat([pts[pts.length - 1]]); }
    const n = Math.max(60, Math.min(800, Math.round(km * 20)));
    const url = 'https://data.geopf.fr/altimetrie/1.0/calcul/alti/rest/elevationLine.json?resource=ign_rge_alti_wld&profil_mode=simple&indent=false'
      + `&sampling=${n}&lon=${v.map(p => p[1].toFixed(5)).join('|')}&lat=${v.map(p => p[0].toFixed(5)).join('|')}`;
    const r = await fetch(url);
    if (!r.ok) throw new Error('altitudes IGN indisponibles');
    const j = await r.json();
    return j.elevations.filter(e => e.z > -100).map(e => [e.lat, e.lon, e.z]);
  }
  function stats(prof) {
    let d = 0, up = 0, down = 0, ref = prof[0][2], min = Infinity, max = -Infinity;
    const xs = [];
    prof.forEach((p, i) => {
      if (i) d += dm(prof[i - 1][0], prof[i - 1][1], p[0], p[1]) / 1000;
      xs.push(d); min = Math.min(min, p[2]); max = Math.max(max, p[2]);
      if (p[2] - ref > 5) { up += p[2] - ref; ref = p[2]; } else if (ref - p[2] > 5) { down += ref - p[2]; ref = p[2]; }
    });
    return { km: d, up: Math.round(up), down: Math.round(down), min: Math.round(min), max: Math.round(max), xs };
  }

  /* ---------- Dessin du profil (SVG à la taille réelle) ---------- */
  function drawProfile(fig, prof, st) {
    const svg = fig.querySelector('svg');
    const draw = () => {
      const W = svg.clientWidth, H = svg.clientHeight; if (!W) return;
      const pl = 38, pb = 18, pt = 6, lo = Math.floor(st.min / 50) * 50, hi = Math.ceil((st.max + 1) / 50) * 50;
      const X = x => pl + x / (st.km || 1) * (W - pl - 6), Y = z => pt + (1 - (z - lo) / (hi - lo || 1)) * (H - pt - pb);
      const line = prof.map((p, i) => `${X(st.xs[i]).toFixed(1)},${Y(p[2]).toFixed(1)}`).join(' ');
      const ticks = [lo, Math.round((lo + hi) / 2 / 10) * 10, hi];
      const kt = W < 420 ? [0, st.km] : [0, st.km / 2, st.km];
      svg.innerHTML = `<polygon points="${X(0)},${Y(lo)} ${line} ${X(st.km)},${Y(lo)}" fill="#c98a2b33"/>
        <polyline points="${line}" fill="none" stroke="#c98a2b" stroke-width="2"/>
        ${ticks.map(t => `<line x1="${pl}" x2="${W - 6}" y1="${Y(t)}" y2="${Y(t)}" stroke="#0001"/><text x="${pl - 4}" y="${Y(t) + 4}" text-anchor="end" font-size="11" fill="#66736c">${t}</text>`).join('')}
        ${kt.map(k => `<text x="${X(k)}" y="${H - 4}" text-anchor="${k ? (k === st.km ? 'end' : 'middle') : 'start'}" font-size="11" fill="#66736c">${fmtKm(k)}</text>`).join('')}
        <line id="hv" y1="${pt}" y2="${H - pb}" stroke="#c8372d" stroke-width="1.5" visibility="hidden"/>`;
      svg.dataset.pl = pl; svg.dataset.w = W;
    };
    const ro = new ResizeObserver(draw); ro.observe(svg); draw();
    const info = fig.parentElement.querySelector('.hov');
    const move = ev => {
      const r = svg.getBoundingClientRect(), x = (ev.touches ? ev.touches[0].clientX : ev.clientX) - r.left;
      const k = (x - 38) / (r.width - 44) * st.km;
      let i = st.xs.findIndex(v => v >= k); if (i < 0) i = st.xs.length - 1;
      const p = prof[i], hv = svg.querySelector('#hv');
      hv.setAttribute('x1', x); hv.setAttribute('x2', x); hv.setAttribute('visibility', 'visible');
      cursor.setLatLng([p[0], p[1]]).addTo(map);
      info.textContent = `${fmtKm(st.xs[i])} · ${Math.round(p[2])} m`;
    };
    svg.addEventListener('mousemove', move); svg.addEventListener('touchmove', move, { passive: true });
  }

  async function profile(key) {
    const [kind, id] = [key.slice(0, key.indexOf(':')), key.slice(key.indexOf(':') + 1)];
    const obj = kind === 'route' ? C.routeById[id] : C.gpx().find(g => g.id === id);
    if (!obj) return;
    const name = kind === 'route' ? C.rName(obj) : obj.name;
    open(`<h3>${esc(name)}</h3><p class="note">Calcul du profil avec les altitudes IGN…</p>`);
    try {
      const pts = chain(obj.lines);
      const prof = await ignProfile(pts);
      if (prof.length < 2) throw new Error('profil vide');
      const st = stats(prof);
      const parts = obj.lines.length > 1 ? `<p class="note">Itinéraire en ${obj.lines.length} morceaux mis bout à bout : profil approximatif.</p>` : '';
      open(`<h3>${esc(name)}</h3>
        <div class="stats"><div><b>${fmtKm(st.km)}</b><span>distance</span></div><div><b>+${st.up} m</b><span>montée</span></div><div><b>−${st.down} m</b><span>descente</span></div>
        <div><b>${walkTime(st.km, st.up, st.down)}</b><span>de marche (sans pauses)</span></div><div><b>${walkTime(st.km * 2, st.up + st.down, st.down + st.up)}</b><span>aller-retour</span></div>
        <div><b>${st.min}–${st.max} m</b><span>altitudes</span></div></div>
        <div class="fig"><svg role="img" aria-label="Profil d'altitude"></svg></div><small class="hov" style="color:var(--mute)">Glisse sur le profil pour voir le point sur la carte.</small>${parts}`);
      drawProfile(body.querySelector('.fig'), prof, st);
    } catch (e) {
      open(`<h3>${esc(name)}</h3><p class="note">Profil indisponible (${esc(e.message)}). Vérifie la connexion.</p>`);
    }
  }

  /* ---------- Météo (Open-Meteo) ---------- */
  const WMO = c => c === 0 ? 'Grand soleil' : c <= 2 ? 'Éclaircies' : c === 3 ? 'Couvert' : c <= 48 ? 'Brouillard' : c <= 57 ? 'Bruine' : c <= 67 ? 'Pluie' : c <= 77 ? 'Neige' : c <= 82 ? 'Averses' : c <= 86 ? 'Averses de neige' : 'Orage';
  const hm = s => s.slice(11, 16).replace(':', ' h ');
  async function meteo(lat, lon, ele, name) {
    open(`<h3>Météo · ${esc(name)}</h3><p class="note">Chargement…</p>`);
    try {
      const u = `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}${ele != null ? '&elevation=' + ele : ''}&timezone=Europe%2FParis&forecast_days=4`
        + '&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_gusts_10m_max,sunrise,sunset'
        + '&hourly=temperature_2m,precipitation_probability,wind_gusts_10m,weather_code';
      const j = await (await fetch(u)).json();
      const d = j.daily, names = ['Aujourd\'hui', 'Demain'];
      const dayLabel = i => names[i] || new Date(d.time[i] + 'T12:00').toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric' });
      const hours = i => [6, 9, 12, 15, 18, 21].map(h => {
        const k = j.hourly.time.indexOf(`${d.time[i]}T${String(h).padStart(2, '0')}:00`); if (k < 0) return '';
        const g = j.hourly.wind_gusts_10m[k];
        return `<div><b>${h} h</b><br>${Math.round(j.hourly.temperature_2m[k])}°<br><small>${WMO(j.hourly.weather_code[k])}</small><br>${j.hourly.precipitation_probability[k]} %<br><span class="${g >= 60 ? 'warn' : ''}">${Math.round(g)} km/h</span></div>`;
      }).join('');
      const render = sel => {
        open(`<h3>Météo · ${esc(name)}${ele != null ? ` <small style="font:400 14px Barlow;color:var(--mute)">à ${ele} m</small>` : ''}</h3>
          <div class="days">${d.time.map((_, i) => `<div class="day${i === sel ? ' on' : ''}" data-day="${i}"><b>${dayLabel(i)}</b>
            <small>${WMO(d.weather_code[i])} · ${Math.round(d.temperature_2m_min[i])}° / ${Math.round(d.temperature_2m_max[i])}°</small>
            <small>Pluie ${d.precipitation_probability_max[i] ?? 0} % · ${d.precipitation_sum[i]} mm</small>
            <small class="${d.wind_gusts_10m_max[i] >= 60 ? 'warn' : ''}">Rafales ${Math.round(d.wind_gusts_10m_max[i])} km/h</small>
            <small>Soleil ${hm(d.sunrise[i])} → ${hm(d.sunset[i])}</small></div>`).join('')}</div>
          <div class="hours">${hours(sel)}</div>
          <small style="color:var(--mute)">Prévisions Open-Meteo${ele != null ? ', corrigées pour l\'altitude du point' : ''}. Rafales en rouge au-delà de 60 km/h.</small>`);
        body.querySelectorAll('[data-day]').forEach(el => el.onclick = () => render(+el.dataset.day));
      };
      render(0);
    } catch {
      open(`<h3>Météo · ${esc(name)}</h3><p class="note">Météo indisponible (pas de réseau ?).</p>`);
    }
  }

  /* ---------- Tracer un parcours collé aux sentiers (BRouter) ---------- */
  let drawing = false, wps = [], wpLayer = L.layerGroup(), track = null, result = null, reqId = 0;
  const btn = document.getElementById('drawBtn');
  function startDraw() {
    drawing = true; wps = []; result = null; wpLayer.clearLayers().addTo(map);
    map.getContainer().style.cursor = 'crosshair';
    btn.classList.add('on');
    if (matchMedia('(max-width:760px)').matches) document.getElementById('side').classList.add('min');
    showDraw();
  }
  function stopDraw() {
    if (!drawing) return;
    drawing = false; wpLayer.remove(); track?.remove(); track = null; map.getContainer().style.cursor = ''; btn.classList.remove('on');
  }
  function showDraw(msg) {
    const st = result;
    open(`<h3>Tracer un parcours</h3>
      ${wps.length < 2 ? '<p style="margin:4px 0">Touche la carte pour poser le départ, puis les points de passage : le tracé suit les sentiers.</p>' : ''}
      ${st ? `<div class="stats"><div><b>${fmtKm(st.km)}</b><span>distance</span></div><div><b>+${st.up} m</b><span>montée</span></div><div><b>−${st.down} m</b><span>descente</span></div><div><b>${walkTime(st.km, st.up, st.down)}</b><span>de marche</span></div></div>` : ''}
      ${msg ? `<p class="note">${esc(msg)}</p>` : ''}
      <div class="row"><button class="btn" data-d="undo" ${wps.length ? '' : 'disabled'}>Retirer le dernier point</button><button class="btn" data-d="loop" ${wps.length > 1 ? '' : 'disabled'}>Revenir au départ</button></div>
      <div class="row" style="align-items:center"><input type="text" id="dName" placeholder="Nom du parcours" style="flex:1;min-width:160px"><button class="btn pri" data-d="save" ${st ? '' : 'disabled'}>Enregistrer dans mes traces</button><button class="btn" data-d="cancel">Annuler</button></div>`);
  }
  async function compute() {
    wpLayer.clearLayers();
    wps.forEach((w, i) => L.circleMarker(w, { radius: 6, color: '#fff', weight: 2, fillColor: i ? '#d6336c' : '#2f6b4f', fillOpacity: 1 }).addTo(wpLayer));
    track?.remove(); track = null; result = null;
    if (wps.length < 2) return showDraw();
    const id = ++reqId;
    showDraw('Calcul du tracé…');
    try {
      const u = `https://brouter.de/brouter?lonlats=${wps.map(w => w[1].toFixed(5) + ',' + w[0].toFixed(5)).join('|')}&profile=hiking-mountain&alternativeidx=0&format=geojson`;
      const r = await fetch(u); if (!r.ok) throw new Error(await r.text());
      const j = await r.json(); if (id !== reqId) return;
      const coords = j.features[0].geometry.coordinates.map(c => [c[1], c[0], c[2]]);
      const st = stats(coords.map(c => [c[0], c[1], c[2] ?? 0]));
      result = { ...st, coords };
      track = L.polyline(coords.map(c => [c[0], c[1]]), { color: '#d6336c', weight: 5, opacity: .85, dashArray: '8 6' }).addTo(map);
      showDraw();
    } catch (e) {
      if (id === reqId) showDraw('Impossible de relier ces points par un sentier : déplace le dernier point. ' + String(e.message || '').slice(0, 80));
    }
  }
  map.on('click', e => { if (!drawing) return; wps.push([e.latlng.lat, e.latlng.lng]); compute(); });
  // En mode tracé, toucher un sommet / un point l'ajoute au parcours au lieu d'ouvrir sa fiche
  map.on('popupopen', e => {
    if (!drawing) return;
    const ll = e.popup.getLatLng(); map.closePopup();
    if (ll) { wps.push([ll.lat, ll.lng]); compute(); }
  });
  body.addEventListener('click', e => {
    const b = e.target.closest('[data-d]'); if (!b || !drawing) return;
    const a = b.dataset.d;
    if (a === 'undo') { wps.pop(); compute(); }
    if (a === 'loop') { wps.push(wps[0]); compute(); }
    if (a === 'cancel') close();
    if (a === 'save' && result) {
      const name = (body.querySelector('#dName').value || '').trim() || 'Mon parcours du ' + new Date().toLocaleDateString('fr-FR');
      const d = new Date(), today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
      C.addGpx({ id: 'g' + Date.now(), name, km: Math.round(result.km * 10) / 10, dplus: result.up, added: today,
        lines: [result.coords.map(c => [+c[0].toFixed(5), +c[1].toFixed(5)])] });
      close(); C.note(`« ${name} » enregistré dans tes traces.`);
    }
  });
  btn.addEventListener('click', () => drawing ? close() : startDraw());
  const Draw = L.Control.extend({ onAdd() {
    const b = L.DomUtil.create('button', 'btn'); b.textContent = 'Tracer'; b.title = 'Tracer un parcours';
    b.style.cssText = 'min-height:34px;padding:0 10px;font-size:13px';
    L.DomEvent.on(b, 'click', ev => { L.DomEvent.stop(ev); drawing ? close() : startDraw(); }); return b;
  } });
  new Draw({ position: 'topleft' }).addTo(map);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !panel.hidden) close(); });

  window.prep = { profile, meteo };
})();
