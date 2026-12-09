// ui/settings/account_pages.js — Ayarlar → Kullanıcı (kendi hesabım) ve Admin (kullanıcılar, izinler, girişler).
// Yalnız sayfa açıldığında yüklenir; arka planda yoklama yok.
(function () {
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const CARD = 'bg-dark-900 border border-gray-800 rounded-lg p-4 space-y-3';
  const BTN = 'px-2.5 py-1 rounded text-xs font-semibold transition whitespace-nowrap';
  const INPUT = 'w-full bg-dark-950 border border-gray-800 rounded px-2.5 py-1.5 text-xs text-gray-100 focus:border-blue-600 outline-none';

  async function api(url, opts) {
    const o = Object.assign({ credentials: 'same-origin', headers: {} }, opts || {});
    if (o.body && typeof o.body !== 'string') {
      o.headers['Content-Type'] = 'application/json';
      o.body = JSON.stringify(o.body);
    }
    const res = await fetch(url, o);
    let data = {};
    try { data = await res.json(); } catch (_) { /* boş yanıt */ }
    if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
    return data;
  }

  function fmtTs(ts) {
    if (!ts) return '—';
    try {
      return new Date(ts).toLocaleString('tr-TR', { timeZone: 'Europe/Istanbul', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
    } catch (_) { return esc(ts); }
  }

  function where(r) {
    const loc = [r.city, r.country].filter(Boolean).join(', ');
    return `${esc(r.ip || '—')}${loc ? ` · ${esc(loc)}` : ''}`;
  }

  function device(r) {
    return [r.device, r.os, r.browser].filter(x => x && x !== 'Bilinmiyor').map(esc).join(' · ') || '—';
  }

  const REASON = { BAD_PASSWORD: 'Hatalı şifre', UNKNOWN_USER: 'Bilinmeyen kullanıcı', LOCKED: 'Kilitli', DISABLED: 'Pasif hesap' };

  function loginRows(list, withUser) {
    if (!list || !list.length) return '<div class="text-xs text-gray-500">Kayıt yok.</div>';
    return `<div class="overflow-x-auto"><table class="w-full text-[11px] font-num">
      <thead><tr class="text-gray-500 text-left"><th class="py-1 pr-3">Zaman (TSİ)</th>${withUser ? '<th class="pr-3">Kullanıcı</th>' : ''}<th class="pr-3">Sonuç</th><th class="pr-3">IP · Konum</th><th>Cihaz</th></tr></thead>
      <tbody>${list.map(r => `<tr class="border-t border-gray-800/70 text-gray-300">
        <td class="py-1 pr-3 whitespace-nowrap">${fmtTs(r.ts)}</td>
        ${withUser ? `<td class="pr-3">${esc(r.username_tried)}</td>` : ''}
        <td class="pr-3 whitespace-nowrap">${r.success ? '<span class="text-emerald-400">Başarılı</span>' : `<span class="text-red-400">${esc(REASON[r.reason] || r.reason || 'Hata')}</span>`}</td>
        <td class="pr-3 whitespace-nowrap">${where(r)}</td><td class="whitespace-nowrap">${device(r)}</td></tr>`).join('')}</tbody></table></div>`;
  }

  function sessionRows(list, revokeFn) {
    if (!list || !list.length) return '<div class="text-xs text-gray-500">Aktif oturum yok.</div>';
    return list.map(s => `<div class="flex items-center justify-between gap-3 border border-gray-800 rounded px-3 py-2 text-[11px]">
      <div class="min-w-0"><div class="text-gray-200 font-semibold">${device(s)} ${s.current ? '<span class="ml-1 text-emerald-400">(bu cihaz)</span>' : ''}</div>
      <div class="text-gray-500 font-num">${where(s)} · son: ${fmtTs(s.last_seen)}</div></div>
      ${s.current ? '' : `<button type="button" class="${BTN} border border-red-800 text-red-300 hover:bg-red-950" data-revoke="${esc(s.id)}">Kapat</button>`}
    </div>`).join('') + (revokeFn ? '' : '');
  }

  // ---------------- Kullanıcı sayfası ----------------
  async function loadSettingsUserPage() {
    const root = document.getElementById('settings-user-root');
    if (!root) return;
    const me = window.SinyalciSession ? window.SinyalciSession.me : null;
    if (!me || me.auth_enabled === false) {
      root.innerHTML = `<div class="${CARD} text-xs text-gray-400">Giriş sistemi kapalı (yerel mod).</div>`;
      return;
    }
    const isAdmin = me.role === 'admin';
    let sec = { sessions: [], logins: [], show_logins: false };
    if (isAdmin) {
      try { sec = await api('/api/v1/me/security'); } catch (e) { /* aşağıda boş gösterilir */ }
    }
    root.innerHTML = `
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div class="${CARD}">
          <div class="text-xs font-bold text-gray-200">Profil</div>
          <div class="grid grid-cols-3 gap-2 text-xs"><span class="text-gray-500">Kullanıcı adı</span><span class="col-span-2 text-gray-100 font-num">${esc(me.username)}</span>
          <span class="text-gray-500">Ad</span><span class="col-span-2 text-gray-100">${esc(me.display_name)}</span>${isAdmin ? `
          <span class="text-gray-500">Rol</span><span class="col-span-2 text-gray-100">Admin</span>` : ''}</div>
          <button type="button" id="acc-logout" class="${BTN} border border-gray-700 text-gray-300 hover:text-white">Çıkış yap</button>
        </div>
        <form id="acc-pw-form" class="${CARD}" autocomplete="off">
          <div class="text-xs font-bold text-gray-200">Şifre değiştir</div>
          <input id="acc-pw-current" type="password" autocomplete="current-password" placeholder="Mevcut şifre" class="${INPUT}" />
          <input id="acc-pw-new" type="password" autocomplete="new-password" placeholder="Yeni şifre (en az 10 karakter)" class="${INPUT}" />
          <input id="acc-pw-new2" type="password" autocomplete="new-password" placeholder="Yeni şifre (tekrar)" class="${INPUT}" />
          <div class="flex items-center gap-3"><button type="submit" class="${BTN} bg-blue-600 hover:bg-blue-500 text-white">Şifreyi değiştir</button>
          <span id="acc-pw-msg" class="text-[11px] text-gray-400"></span></div>
          <p class="text-[10px] text-gray-500">Şifre değişince tüm oturumlarınız kapanır; yeniden giriş yaparsınız.</p>
        </form>
      </div>
      ${isAdmin ? `<div class="${CARD}"><div class="text-xs font-bold text-gray-200">Aktif oturumlarım</div><div id="acc-sessions" class="space-y-2">${sessionRows(sec.sessions)}</div></div>` : ''}
      ${isAdmin && sec.show_logins ? `<div id="acc-logins" class="${CARD}"><div class="text-xs font-bold text-gray-200">Giriş geçmişim (son 20)</div>${loginRows(sec.logins, false)}</div>` : ''}`;

    document.getElementById('acc-logout').onclick = () => window.SinyalciSession && window.SinyalciSession.logout();
    root.querySelectorAll('[data-revoke]').forEach(b => b.onclick = async () => {
      try { await api(`/api/v1/me/sessions/${encodeURIComponent(b.dataset.revoke)}/revoke`, { method: 'POST' }); loadSettingsUserPage(); }
      catch (e) { alert(e.message); }
    });
    document.getElementById('acc-pw-form').onsubmit = async (ev) => {
      ev.preventDefault();
      const msg = document.getElementById('acc-pw-msg');
      const cur = document.getElementById('acc-pw-current').value;
      const n1 = document.getElementById('acc-pw-new').value;
      const n2 = document.getElementById('acc-pw-new2').value;
      if (n1.length < 10) { msg.textContent = 'Yeni şifre en az 10 karakter olmalı.'; msg.className = 'text-[11px] text-red-400'; return; }
      if (n1 !== n2) { msg.textContent = 'Yeni şifreler eşleşmiyor.'; msg.className = 'text-[11px] text-red-400'; return; }
      try {
        await api('/api/v1/me/password', { method: 'POST', body: { current_password: cur, new_password: n1 } });
        msg.textContent = 'Şifre değişti. Girişe yönlendiriliyorsunuz...'; msg.className = 'text-[11px] text-emerald-400';
        setTimeout(() => window.location.replace('/login'), 1200);
      } catch (e) { msg.textContent = e.message; msg.className = 'text-[11px] text-red-400'; }
    };
  }

  // ---------------- Admin sayfası ----------------
  let adminCache = null;

  function pageChecks(catalog, selected, uid) {
    return catalog.map(p => `<label class="inline-flex items-center gap-1.5 mr-3 mb-1 text-[11px] ${p.sensitive ? 'text-amber-300' : 'text-gray-300'}">
      <input type="checkbox" class="accent-blue-500" data-page-of="${uid}" value="${esc(p.key)}" ${selected.includes(p.key) ? 'checked' : ''}/>${esc(p.label)}${p.sensitive ? ' ⚠' : ''}</label>`).join('');
  }

  // ---------------- Link ile erişim (24 saatlik paylaşım anahtarı) ----------------
  function fmtLeft(sec) {
    sec = Math.max(0, Number(sec) || 0);
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
    return h ? `${h} sa ${m} dk` : `${m} dk`;
  }

  function shareCard(st) {
    if (!st) return '';
    const cat = st.page_catalog || [];
    const head = '<div class="text-xs font-bold text-gray-200">Link ile erişim</div>';
    const help = '<p class="text-[11px] text-gray-400">Açıkken gezdiğiniz her sayfanın adresinde <span class="font-num">?t=…</span> anahtarı durur. Adres çubuğundaki linki yapay zekâ aracına ya da bir kişiye gönderin: giriş yapmadan o sayfayı <b>yalnız görüntüler</b> (işlem/ayar değiştiremez). 24 saat sonra ya da Kapat ile tüm linkler geçersiz olur.</p>';
    if (!st.active) {
      return `<div id="share-card" class="${CARD}">${head}${help}
        <div><div class="text-[11px] text-gray-500 mb-1">Linki açanın görebileceği sayfalar</div>${pageChecks(cat, st.pages || [], 'share')}</div>
        <div class="flex items-center gap-3"><button type="button" id="share-enable" class="${BTN} bg-emerald-700 hover:bg-emerald-600 text-white">Etkinleştir (24 saat)</button>
        <span id="share-msg" class="text-[11px] text-gray-400"></span></div></div>`;
    }
    const pages = (st.pages || []).map(k => (cat.find(c => c.key === k) || { label: k }).label).join(', ');
    return `<div id="share-card" class="${CARD} border-emerald-800">${head}
      <div class="flex flex-wrap items-center gap-2 text-xs">
        <span class="px-2 py-1 rounded border border-emerald-800 text-emerald-300 bg-emerald-950/40 font-bold">AÇIK</span>
        <span class="text-gray-400">Anahtar</span><span id="share-token" class="font-num font-bold text-gray-100">${esc(st.token)}</span>
        <span class="text-gray-400">· kalan <b id="share-left" class="text-gray-200">${fmtLeft(st.expires_in_sec)}</b></span>
      </div>
      <div class="text-[11px] text-gray-500">Görünen sayfalar: ${esc(pages)}</div>
      ${help}
      <div class="flex flex-wrap items-center gap-2">
        <button type="button" id="share-copy" class="${BTN} bg-blue-600 hover:bg-blue-500 text-white">🔗 Bu sayfanın linkini kopyala</button>
        <button type="button" id="share-disable" class="${BTN} border border-red-800 text-red-300 hover:bg-red-950">Kapat</button>
        <span id="share-msg" class="text-[11px] text-gray-400"></span>
      </div></div>`;
  }

  function bindShareCard(root, checked) {
    const msg = () => document.getElementById('share-msg');
    const after = async () => {
      if (window.SinyalciSession && window.SinyalciSession.reload) await window.SinyalciSession.reload();
      await loadSettingsAdminPage();
    };
    const en = document.getElementById('share-enable');
    if (en) en.onclick = async () => {
      try { await api('/api/v1/admin/share', { method: 'POST', body: { pages: checked('share') } }); await after(); }
      catch (e) { const m = msg(); if (m) { m.textContent = e.message; m.className = 'text-[11px] text-red-400'; } }
    };
    const dis = document.getElementById('share-disable');
    if (dis) dis.onclick = async () => {
      if (!confirm('Link ile erişim kapatılsın mı? Gönderilmiş tüm linkler hemen çalışmaz olur.')) return;
      try { await api('/api/v1/admin/share', { method: 'DELETE' }); await after(); }
      catch (e) { alert(e.message); }
    };
    const cp = document.getElementById('share-copy');
    if (cp) cp.onclick = async () => {
      let ok = false;
      try { if (navigator.clipboard) { await navigator.clipboard.writeText(window.location.href); ok = true; } } catch (_) { ok = false; }
      const m = msg();
      if (m) { m.textContent = ok ? 'Kopyalandı: ' + window.location.href : 'Adres çubuğundan kopyalayın.'; m.className = 'text-[11px] text-emerald-300 break-all'; }
    };
  }

  function showSecret(title, username, password) {
    const box = document.getElementById('adm-secret');
    if (!box) return;
    box.innerHTML = `<div class="border border-emerald-800 bg-emerald-950/40 rounded-lg p-3 text-xs space-y-1.5">
      <div class="font-bold text-emerald-300">${esc(title)}</div>
      <div class="font-num text-gray-100">Kullanıcı: <b>${esc(username)}</b> · Şifre: <b id="adm-secret-pw">${esc(password)}</b></div>
      <div class="flex gap-2"><button type="button" id="adm-secret-copy" class="${BTN} border border-emerald-700 text-emerald-200">Kopyala</button>
      <button type="button" id="adm-secret-close" class="${BTN} border border-gray-700 text-gray-300">Kapat</button></div>
      <p class="text-[10px] text-gray-400">Bu şifre yalnız şimdi gösterilir; sunucuda düz metin saklanmaz. Kişiye güvenli kanaldan iletin.</p></div>`;
    document.getElementById('adm-secret-copy').onclick = () => {
      try { navigator.clipboard.writeText(`Kullanıcı: ${username}\nŞifre: ${password}`); } catch (_) { /* yoksay */ }
    };
    document.getElementById('adm-secret-close').onclick = () => { box.innerHTML = ''; };
  }

  async function loadSettingsAdminPage() {
    const root = document.getElementById('settings-admin-root');
    if (!root) return;
    const me = window.SinyalciSession ? window.SinyalciSession.me : null;
    if (me && me.role !== 'admin') { root.innerHTML = ''; return; }
    if (me && me.auth_enabled === false) {
      root.innerHTML = `<div class="${CARD} text-xs text-gray-400">Giriş sistemi kapalı (yerel mod).</div>`;
      return;
    }
    let users, logins, share;
    try {
      [users, logins, share] = await Promise.all([api('/api/v1/admin/users'), api('/api/v1/admin/logins?limit=50'),
        api('/api/v1/admin/share').catch(() => null)]);
    } catch (e) {
      root.innerHTML = `<div class="${CARD} text-xs text-red-400">${esc(e.message)}</div>`;
      return;
    }
    adminCache = users;
    const cat = users.page_catalog || [];
    const rows = (users.users || []).map(u => {
      const last = u.last_login_info;
      const isAdm = u.role === 'admin';
      return `<div class="border border-gray-800 rounded-lg p-3 space-y-2 ${u.active ? '' : 'opacity-60'}" data-user="${u.id}">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div class="min-w-0"><span class="text-sm font-bold text-gray-100">${esc(u.display_name || u.username)}</span>
            <span class="text-[11px] text-gray-500 font-num ml-1">@${esc(u.username)}</span>
            <span class="ml-2 text-[10px] px-1.5 py-0.5 rounded border ${isAdm ? 'border-amber-800 text-amber-300' : 'border-sky-800 text-sky-300'}">${isAdm ? 'Admin' : 'Uzman'}</span>
            ${u.active ? '' : '<span class="ml-1 text-[10px] px-1.5 py-0.5 rounded border border-red-800 text-red-300">Pasif</span>'}
            <span class="ml-1 text-[10px] text-gray-400">${u.active_sessions || 0} aktif oturum</span></div>
          <div class="flex flex-wrap gap-1.5">
            ${isAdm ? '' : `<button type="button" class="${BTN} bg-blue-600 hover:bg-blue-500 text-white" data-act="save" data-id="${u.id}">İzinleri kaydet</button>`}
            <button type="button" class="${BTN} border border-gray-700 text-gray-200 hover:text-white" data-act="reset" data-id="${u.id}" data-name="${esc(u.username)}">Şifre sıfırla</button>
            <button type="button" class="${BTN} border border-gray-700 text-gray-200 hover:text-white" data-act="revoke" data-id="${u.id}">Oturumları kapat</button>
            <button type="button" class="${BTN} border border-gray-700 text-gray-200 hover:text-white" data-act="activity" data-id="${u.id}">Kayıtlar</button>
            ${isAdm ? '' : `<button type="button" class="${BTN} border ${u.active ? 'border-amber-800 text-amber-300' : 'border-emerald-800 text-emerald-300'}" data-act="toggle" data-id="${u.id}" data-active="${u.active ? 1 : 0}">${u.active ? 'Pasifleştir' : 'Etkinleştir'}</button>
            <button type="button" class="${BTN} border border-red-800 text-red-300 hover:bg-red-950" data-act="delete" data-id="${u.id}" data-name="${esc(u.username)}">Sil</button>`}
          </div>
        </div>
        ${isAdm ? '<div class="text-[11px] text-gray-500">Admin tüm sayfaları görür ve tüm işlemleri yapar.</div>' :
          `<div>${pageChecks(cat, u.pages || [], u.id)}</div>`}
        <div class="text-[11px] text-gray-500 font-num">Son giriş: ${last ? `${fmtTs(last.ts)} · ${where(last)} · ${device(last)}` : '—'}</div>
        <div id="adm-activity-${u.id}"></div>
      </div>`;
    }).join('');

    root.innerHTML = `
      ${shareCard(share)}
      <div id="adm-secret"></div>
      <form id="adm-new-form" class="${CARD}" autocomplete="off">
        <div class="text-xs font-bold text-gray-200">Yeni uzman ekle</div>
        <div class="grid grid-cols-1 md:grid-cols-2 gap-2">
          <input id="adm-new-username" placeholder="Kullanıcı adı (ör. trader.ali)" class="${INPUT}" />
          <input id="adm-new-display" placeholder="Görünen ad" class="${INPUT}" />
        </div>
        <div>${pageChecks(cat, ['cockpit'], 'new')}</div>
        <div class="flex items-center gap-3"><button type="submit" class="${BTN} bg-emerald-700 hover:bg-emerald-600 text-white">Ekle ve şifre üret</button>
        <span id="adm-new-msg" class="text-[11px] text-gray-400"></span></div>
        <p class="text-[10px] text-gray-500">⚠ işaretli sayfalar strateji ayrıntısı içerir. Uzmanlar hiçbir sayfada işlem/ayar değiştiremez.</p>
      </form>
      <div class="${CARD}"><div class="text-xs font-bold text-gray-200">Kullanıcılar &amp; sayfa izinleri</div><div class="space-y-2">${rows || '<div class="text-xs text-gray-500">Kullanıcı yok.</div>'}</div></div>
      <div class="${CARD}"><div class="flex items-center justify-between"><div class="text-xs font-bold text-gray-200">Son girişler (IP · konum · cihaz)</div>
        <button type="button" id="adm-refresh" class="${BTN} border border-gray-700 text-gray-300">Yenile</button></div>${loginRows(logins.logins, true)}</div>`;

    const checked = (uid) => Array.from(root.querySelectorAll(`input[data-page-of="${uid}"]:checked`)).map(i => i.value);
    document.getElementById('adm-refresh').onclick = loadSettingsAdminPage;
    bindShareCard(root, checked);
    document.getElementById('adm-new-form').onsubmit = async (ev) => {
      ev.preventDefault();
      const msg = document.getElementById('adm-new-msg');
      const username = document.getElementById('adm-new-username').value.trim();
      try {
        const r = await api('/api/v1/admin/users', { method: 'POST', body: {
          username, display_name: document.getElementById('adm-new-display').value.trim(), pages: checked('new') } });
        await loadSettingsAdminPage();
        showSecret('Uzman eklendi', r.user.username, r.temporary_password);
      } catch (e) { msg.textContent = e.message; msg.className = 'text-[11px] text-red-400'; }
    };
    root.querySelectorAll('[data-act]').forEach(b => b.onclick = async () => {
      const id = b.dataset.id;
      try {
        if (b.dataset.act === 'save') {
          await api(`/api/v1/admin/users/${id}`, { method: 'PUT', body: { pages: checked(id) } });
          b.textContent = 'Kaydedildi ✓'; setTimeout(loadSettingsAdminPage, 700);
        } else if (b.dataset.act === 'reset') {
          if (!confirm(`${b.dataset.name} için yeni şifre üretilsin mi? Açık oturumları kapanır.`)) return;
          const r = await api(`/api/v1/admin/users/${id}/reset-password`, { method: 'POST' });
          await loadSettingsAdminPage();
          showSecret('Şifre sıfırlandı', b.dataset.name, r.temporary_password);
        } else if (b.dataset.act === 'revoke') {
          const r = await api(`/api/v1/admin/users/${id}/revoke-sessions`, { method: 'POST' });
          b.textContent = `${r.revoked} oturum kapatıldı`; setTimeout(loadSettingsAdminPage, 900);
        } else if (b.dataset.act === 'toggle') {
          await api(`/api/v1/admin/users/${id}`, { method: 'PUT', body: { active: b.dataset.active !== '1' } });
          loadSettingsAdminPage();
        } else if (b.dataset.act === 'delete') {
          if (!confirm(`${b.dataset.name} kalıcı olarak silinsin mi?`)) return;
          await api(`/api/v1/admin/users/${id}`, { method: 'DELETE' });
          loadSettingsAdminPage();
        } else if (b.dataset.act === 'activity') {
          const box = document.getElementById(`adm-activity-${id}`);
          if (box.innerHTML) { box.innerHTML = ''; return; }
          const r = await api(`/api/v1/admin/users/${id}/activity`);
          const acc = (r.access || []).slice(0, 30).map(a => `<div class="font-num text-[11px] text-gray-400">${fmtTs(a.ts)} · ${esc(a.event)} · ${esc(a.path)} ${a.status >= 400 ? `<span class="text-red-400">${a.status}</span>` : ''}</div>`).join('');
          box.innerHTML = `<div class="mt-2 space-y-2 border-t border-gray-800 pt-2">
            <div class="text-[11px] font-bold text-gray-300">Aktif oturumlar</div>${sessionRows(r.sessions)}
            <div class="text-[11px] font-bold text-gray-300">Girişler</div>${loginRows(r.logins, false)}
            <div class="text-[11px] font-bold text-gray-300">Erişim (sayfa açılışı / ret)</div>${acc || '<div class="text-xs text-gray-500">Kayıt yok.</div>'}</div>`;
          box.querySelectorAll('[data-revoke]').forEach(x => x.onclick = async () => {
            await api(`/api/v1/admin/sessions/${encodeURIComponent(x.dataset.revoke)}/revoke`, { method: 'POST' });
            box.innerHTML = ''; b.click();
          });
        }
      } catch (e) { alert(e.message); }
    });
  }

  window.loadSettingsUserPage = loadSettingsUserPage;
  window.loadSettingsAdminPage = loadSettingsAdminPage;
})();
