// ui/strategy.js — Strateji sayfası: tek karar zinciri (INVARIANT 8). Karar vermez; /strategy/pipeline'ı gösterir.
(function () {
  const CLS = { ok: 'border-emerald-700', warn: 'border-amber-700', stop: 'border-red-800', idle: 'border-gray-800' };
  const SIGNAL_STATUS = { ACTIVE: 'Bekliyor', EXECUTED: 'İşleme dönüştü', EXPIRED: 'Düştü', CANCELLED: 'İptal edildi' };
  let lastPipeline = null;

  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  function fmtTime(iso) {
    if (!iso) return '-';
    return new Date(iso).toLocaleString('tr-TR', { timeZone: 'Europe/Istanbul', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  }
  function stageTitle(d, id) {
    const i = d.stages.findIndex(s => s.id === id);
    return i >= 0 ? `${i + 1}. ${d.stages[i].title}` : id;
  }

  function renderStages(d) {
    const el = document.getElementById('strat-chain-stages');
    if (!el) return;
    el.innerHTML = d.stages.map((s, i) => {
      const f = (d.funnel.stages || []).find(x => x.id === s.id) || { entered: 0, stopped: 0 };
      const passed = f.entered - f.stopped;
      const cls = f.entered === 0 ? CLS.idle : (f.stopped === 0 ? CLS.ok : (passed > 0 ? CLS.warn : CLS.stop));
      const count = f.entered === 0 ? 'Bugün aday gelmedi' : `Bugün ${f.entered} aday geldi · ${passed} geçti`;
      const notes = (s.notes || []).map(n => `<div class="text-[10px] text-amber-400 mt-1">⚠ ${esc(n)}</div>`).join('');
      return `<div class="p-2.5 rounded bg-dark-950 border ${cls}">
        <div class="text-[10px] text-gray-500 font-num">${i + 1}. adım ${i < d.stages.length - 1 ? '→' : ''}</div>
        <div class="font-bold text-gray-100">${esc(s.title)}</div>
        <div class="text-[11px] text-gray-300 mt-1">${esc(s.plain)}</div>
        <div class="text-[10px] text-gray-400 mt-1 font-num">${esc(s.rule)}</div>
        <div class="text-[10px] text-blue-300 mt-1 font-num">${esc(count)}</div>${notes}
      </div>`;
    }).join('');
  }

  function renderSymbols(d) {
    const el = document.getElementById('strat-symbols');
    if (!el) return;
    if (!d.symbols.length) { el.innerHTML = '<div class="text-gray-500">Henüz tarama kaydı yok (piyasa kapalıyken de tarama sürer; ilk döngüden sonra dolar).</div>'; return; }
    el.innerHTML = d.symbols.map(r => {
      const color = r.code === 'OPENED' ? 'text-emerald-400' : (['data', 'setup'].includes(r.stage) ? 'text-gray-400' : 'text-amber-400');
      return `<div class="p-2 rounded bg-dark-950 border border-gray-800">
        <div class="flex justify-between gap-2"><span class="font-bold text-gray-100 font-mono">${esc(r.symbol)}</span>
          <span class="text-[10px] text-gray-500 font-num">${fmtTime(r.ts)} · puan ${esc(r.score)}/100 · ${esc(r.setup)}</span></div>
        <div class="${color}">${esc(stageTitle(d, r.stage))}: ${esc(r.label)}${r.detail ? ' (' + esc(r.detail) + ')' : ''}</div>
        <div class="text-[10px] text-gray-500">${(r.reasons || []).map(esc).join(' · ')}</div>
      </div>`;
    }).join('');
  }

  function renderFunnel(d) {
    const el = document.getElementById('strat-funnel');
    if (!el) return;
    const f = d.funnel;
    if (!f.bars) { el.innerHTML = `<div class="text-gray-500">${esc(f.day || '')} için henüz kayıt yok.</div>`; return; }
    const max = Math.max(1, f.stages[0].entered);
    el.innerHTML = `<div class="text-[10px] text-gray-500 mb-1 font-num">Gün ${esc(f.day)} · ${f.bars} aday (sembol × saatlik mum)</div>` +
      f.stages.map((s, i) => {
        const reasons = s.reasons.map(r => `${esc(r.label)}: ${r.count}`).join(' · ');
        return `<div>
          <div class="flex justify-between"><span class="text-gray-200">${i + 1}. ${esc(d.stages[i].title)}</span>
            <span class="font-num text-gray-300">${s.entered}${s.stopped ? ' · elenen ' + s.stopped : ''}</span></div>
          <div class="h-1.5 bg-dark-950 rounded"><div class="h-1.5 bg-blue-600 rounded" style="width:${Math.round(100 * s.entered / max)}%"></div></div>
          ${reasons ? `<div class="text-[10px] text-amber-400">${reasons}</div>` : ''}
        </div>`;
      }).join('');
  }

  function renderRecent(d) {
    const el = document.getElementById('strat-recent');
    if (!el) return;
    if (!d.recent.length) { el.innerHTML = '<div class="text-gray-500">Henüz sinyal yok.</div>'; return; }
    el.innerHTML = d.recent.map(r => {
      const dir = r.direction === 'BUY' ? '<span class="text-emerald-400 font-bold">AL</span>' : '<span class="text-red-400 font-bold">SAT</span>';
      let outcome = SIGNAL_STATUS[r.status] || r.status;
      if (r.invalidation_label) outcome += ` (${r.invalidation_label})`;
      if (r.trade) {
        outcome = r.trade.status === 'OPEN' ? `İşlem #${r.trade.id} açık`
          : `İşlem #${r.trade.id} kapandı: ${r.trade.exit_reason || ''} ${r.trade.pnl != null ? (r.trade.pnl >= 0 ? '+' : '') + Number(r.trade.pnl).toFixed(2) + ' $' : ''}`;
      }
      return `<div class="p-2 rounded bg-dark-950 border border-gray-800">
        <div class="flex justify-between gap-2"><span>${fmtTime(r.time)} · <span class="font-mono text-gray-100">${esc(r.symbol)}</span> ${dir} · puan ${esc(r.score)}</span>
          <span class="text-[10px] text-gray-300">${esc(outcome)}</span></div>
        <div class="text-[10px] text-gray-400">${(r.reasons || []).map(esc).join(' · ')}</div>
        <div class="text-[10px] text-gray-500 font-num">Giriş ${esc(r.entry)} · SL ${esc(r.sl)} · TP ${esc(r.tp)}</div>
      </div>`;
    }).join('');
  }

  function renderChanges(d) {
    const el = document.getElementById('strat-changes');
    if (!el) return;
    el.innerHTML = d.changes.length ? d.changes.map(c => `<div class="p-2 rounded bg-dark-950 border border-gray-800">
        <div class="flex justify-between gap-2"><span class="font-bold text-gray-100">${esc(c.title)}</span>
          <span class="text-[10px] text-gray-500 font-num">${esc(c.date)} · ${esc(c.kind)}</span></div>
        <div class="text-gray-300">${esc(c.what)}</div>
        <div class="text-[10px] text-gray-400">Neden: ${esc(c.why)}</div>
        ${c.evidence ? `<div class="text-[10px] text-gray-500">Kanıt: ${esc(c.evidence)}</div>` : ''}
      </div>`).join('') : '<div class="text-gray-500">Kayıt yok.</div>';
  }

  function updateChainBadge() {
    const el = document.getElementById('score-badge');
    if (!el || !lastPipeline || typeof currentSymbol === 'undefined' || !currentSymbol) return;
    const r = (lastPipeline.symbols || []).find(x => x.symbol === String(currentSymbol).toUpperCase());
    el.innerText = r ? `${r.score}/100 · ${r.label}` : 'Bu sembol taranmıyor (izleme listesinde değil)';
    el.title = 'Karar zincirinin bu semboldeki son kararı (ayrıntı: Strateji sayfası)';
  }

  async function loadStrategyPipeline() {
    try {
      const res = await fetch('/api/v1/strategy/pipeline');
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const d = await res.json();
      lastPipeline = d;
      renderStages(d); renderSymbols(d); renderFunnel(d); renderRecent(d); renderChanges(d);
      if (window.renderStrategyGuide) window.renderStrategyGuide(d);
      if (window.renderStrategyCoreCard) window.renderStrategyCoreCard(d);   // Ayarlar → Strateji çekirdek kartı (aynı fetch)
      const up = document.getElementById('strat-chain-updated');
      if (up) up.innerText = `Güncellendi ${fmtTime(new Date().toISOString())} · Otopilot ${d.autopilot_enabled ? 'açık' : 'kapalı'}`;
      updateChainBadge();
      // Duraklat düğmesi otopilot anahtarının kendisidir: gerçek durumu göster
      if (typeof isPaused !== 'undefined') {
        isPaused = !d.autopilot_enabled;
        const pb = document.getElementById('pause-btn');
        if (pb) pb.innerText = isPaused ? 'DEVAM ETTİR' : 'DURAKLAT';
      }
    } catch (e) {
      const el = document.getElementById('strat-chain-stages');
      if (el) el.innerHTML = `<div class="text-red-400">Zincir bilgisi alınamadı: ${esc(e.message)}</div>`;
    }
  }

  window.loadStrategyPipeline = loadStrategyPipeline;
  window.updateChainBadge = updateChainBadge;
  setInterval(() => {
    if (typeof activeTab !== 'undefined' && (activeTab === 'strategy' || activeTab === 'cockpit')) loadStrategyPipeline();
  }, 20000);
  loadStrategyPipeline();
})();
