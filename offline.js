/* Mode hors-ligne : service worker + enregistrement d'une zone de carte (Plan IGN). */
(() => {
  const C = window.carnet;
  const info = document.getElementById('offInfo'), btn = document.getElementById('offBtn');
  const say = t => { info.style.display = 'block'; info.textContent = t; };
  const IGN = (z, x, y) => `https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&STYLE=normal&FORMAT=image/png&TILEMATRIXSET=PM&TILEMATRIX=${z}&TILEROW=${y}&TILECOL=${x}`;
  const MAXZ = 16, LIMIT = 2500;

  if ('serviceWorker' in navigator && location.protocol !== 'file:') {
    navigator.serviceWorker.register('sw.js').catch(() => {});
  } else {
    btn.disabled = true; say('Le mode hors-ligne demande d\'ouvrir l\'appli par son adresse web (pas en fichier local).');
  }

  const tile = (lat, lon, z) => {
    const n = 2 ** z, x = Math.floor((lon + 180) / 360 * n);
    const r = lat * Math.PI / 180, y = Math.floor((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2 * n);
    return [x, y];
  };
  function tilesFor(b) {
    const out = [], z0 = Math.max(8, Math.min(C.map.getZoom(), MAXZ) - 3);
    for (let z = z0; z <= MAXZ; z++) {
      const [x1, y1] = tile(b.getNorth(), b.getWest(), z), [x2, y2] = tile(b.getSouth(), b.getEast(), z);
      for (let x = x1; x <= x2; x++) for (let y = y1; y <= y2; y++) out.push(IGN(z, x, y));
    }
    return out;
  }

  let armed = null;
  btn.addEventListener('click', async () => {
    const list = tilesFor(C.map.getBounds());
    if (list.length > LIMIT) { armed = null; return say(`Zone trop grande (${list.length} images de carte). Zoome davantage sur ta rando, puis réessaie.`); }
    if (armed !== list.length) {   // premier clic : annoncer le volume, deuxième clic : lancer
      armed = list.length; btn.textContent = 'Confirmer l\'enregistrement';
      return say(`${list.length} images de carte, environ ${Math.round(list.length * 0.04)} Mo. Touche « Confirmer » pour lancer (en Wi-Fi de préférence).`);
    }
    armed = null; btn.disabled = true;
    const cache = await caches.open('tiles-offline');
    let done = 0, fail = 0, i = 0;
    const worker = async () => {
      while (i < list.length) {
        const url = list[i++];
        try {
          if (!(await cache.match(url))) {
            const r = await fetch(url, { mode: 'cors' });
            if (!r.ok) throw 0;
            await cache.put(url, r);
          }
        } catch { fail++; }
        done++;
        if (done % 20 === 0 || done === list.length) say(`Enregistrement… ${done} / ${list.length}`);
      }
    };
    await Promise.all(Array.from({ length: 6 }, worker));
    btn.disabled = false; btn.textContent = 'Enregistrer la zone affichée';
    say(fail ? `Zone enregistrée, ${fail} image(s) manquante(s) : relance pour compléter.` : 'Zone enregistrée ✓ Sans réseau, choisis le fond « Plan IGN ».');
  });

  document.getElementById('offClear').addEventListener('click', async () => {
    await caches.delete('tiles-offline'); await caches.delete('tiles-recent');
    say('Cartes hors-ligne supprimées.');
  });

  // Sans réseau : basculer automatiquement sur le Plan IGN (celui qu'on enregistre)
  const toIgn = () => {
    const ign = C.bases['Plan IGN'];
    if (C.map.hasLayer(ign)) return;
    for (const l of Object.values(C.bases)) C.map.removeLayer(l);
    ign.addTo(C.map);
    C.note('Hors-ligne : fond « Plan IGN » affiché (zones enregistrées).');
  };
  window.addEventListener('offline', toIgn);
  if (!navigator.onLine) toIgn();
})();
