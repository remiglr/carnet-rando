/* Synchronisation des lieux, repères et traces GPX avec Supabase.
   Chaque élément (kind = mine | mark | gpx) est une ligne de carnet_items,
   protégée par RLS : chaque compte ne voit que ses propres lignes.
   Règle : la modification la plus récente gagne. */
(() => {
  const box = document.getElementById('sync');
  const cfg = window.CARNET_CONFIG || {};
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  if (!cfg.supabaseUrl || !cfg.supabaseKey) { box.innerHTML = '<p class="note">Synchronisation pas encore configurée (config.js).</p>'; return; }
  if (!window.supabase) { box.innerHTML = '<p class="note">Synchronisation indisponible : ouvre l\'appli une fois avec du réseau.</p>'; return; }

  const sb = supabase.createClient(cfg.supabaseUrl, cfg.supabaseKey, { auth: { persistSession: true, autoRefreshToken: true } });
  const T = 'carnet_items';
  let user = null, busy = false, last = null, msg = '', timer = null;
  const pullKey = () => 'rando.lastPull.' + user.id;

  function view() {
    if (!user) {
      box.innerHTML = `<p style="font-size:14px;margin:4px 0">Connecte-toi pour retrouver tes lieux sur tous tes appareils.</p>
        <form id="sForm"><input type="email" id="sMail" placeholder="E-mail" autocomplete="email" required>
        <input type="password" id="sPass" placeholder="Mot de passe (8 caractères min.)" autocomplete="current-password" minlength="8" required>
        <div class="row"><button class="btn pri" data-act="in">Se connecter</button><button class="btn" data-act="up">Créer un compte</button></div></form>
        ${msg ? `<p class="note">${esc(msg)}</p>` : ''}`;
      return;
    }
    const n = window.carnet.pending().length;
    box.innerHTML = `<p style="margin:4px 0">Connecté : <b>${esc(user.email)}</b></p>
      <p class="note">${busy ? 'Synchronisation…' : !navigator.onLine ? `Hors-ligne : ${n} modification(s) en attente, envoyées au retour du réseau.` : last ? `<span class="ok">À jour</span> · dernière synchro ${last.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}${n ? ` · ${n} en attente` : ''}` : 'Pas encore synchronisé.'}${msg ? '<br>' + esc(msg) : ''}</p>
      <div class="row"><button class="btn" id="sNow">Synchroniser maintenant</button><button class="btn" id="sOut">Se déconnecter</button></div>`;
    box.querySelector('#sNow').onclick = () => sync();
    box.querySelector('#sOut').onclick = async () => { await sb.auth.signOut(); };
  }

  box.addEventListener('click', async e => {
    const b = e.target.closest('[data-act]'); if (!b) return;
    e.preventDefault();
    const f = box.querySelector('#sForm'); if (!f.reportValidity()) return;
    const email = box.querySelector('#sMail').value.trim(), password = box.querySelector('#sPass').value;
    msg = 'Un instant…'; b.disabled = true;
    try {
      if (b.dataset.act === 'up') {
        const { data, error } = await sb.auth.signUp({ email, password, options: { emailRedirectTo: location.origin + location.pathname } });
        if (error) throw error;
        msg = data.session ? '' : 'Compte créé : clique sur le lien reçu par e-mail pour le confirmer, puis reviens te connecter ici.';
      } else {
        const { error } = await sb.auth.signInWithPassword({ email, password });
        if (error) throw error;
        msg = '';
      }
    } catch (err) {
      msg = /Invalid login/i.test(err.message) ? 'E-mail ou mot de passe incorrect (ou compte pas encore confirmé).' : 'Erreur : ' + err.message;
    }
    view();
  });

  async function sync() {
    if (busy || !user || !navigator.onLine) { view(); return; }
    busy = true; msg = ''; view();
    try {
      // 1. Récupérer ce qui a changé ailleurs depuis la dernière fois
      const since = localStorage.getItem(pullKey()) || '1970-01-01T00:00:00Z';
      let rows = [], from = 0, maxS = since;
      for (;;) {
        const { data, error } = await sb.from(T).select('kind,id,data,deleted,updated_at,synced_at')
          .gt('synced_at', since).order('synced_at').range(from, from + 499);
        if (error) throw error;
        rows = rows.concat(data);
        if (data.length < 500) break;
        from += 500;
      }
      for (const r of rows) if (r.synced_at > maxS) maxS = r.synced_at;
      const got = window.carnet.apply(rows);

      // 2. Envoyer mes modifications locales
      const pend = window.carnet.pending();
      for (let i = 0; i < pend.length; i += 100) {
        const chunk = pend.slice(i, i + 100);
        const { error } = await sb.from(T).upsert(chunk.map(p => ({
          kind: p.kind, id: p.id, data: p.data, deleted: p.deleted, updated_at: new Date(p.u).toISOString()
        })), { onConflict: 'user_id,kind,id' });
        if (error) throw error;
        window.carnet.done(chunk.map(p => p.key));
      }
      localStorage.setItem(pullKey(), maxS);
      last = new Date();
      if (got) msg = `${got} élément(s) reçu(s) d'un autre appareil.`;
    } catch (err) {
      msg = 'Synchro impossible : ' + (err.message || err);
    }
    busy = false; view();
  }
  const soon = (ms = 2500) => { clearTimeout(timer); timer = setTimeout(sync, ms); };

  sb.auth.onAuthStateChange((_ev, session) => {
    const was = user?.id; user = session?.user || null;
    view();
    if (user && user.id !== was) soon(100);
  });
  window.addEventListener('carnet-change', () => { if (user) { view(); soon(); } });
  window.addEventListener('online', () => soon(500));
  window.addEventListener('offline', view);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') soon(300); });
  setInterval(() => { if (document.visibilityState === 'visible') sync(); }, 5 * 60 * 1000);
  view();
})();
