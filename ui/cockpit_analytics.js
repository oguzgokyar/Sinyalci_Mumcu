// ui/cockpit_analytics.js — Canlı Kokpit › "Canlı Durum" / "Analizler" alt sekme denetleyicisi
(function () {
  window.activeCockpitSubtab = window.activeCockpitSubtab || 'live';
  const analyticsGate = window.ViewRuntime.latest();
  let selectedAnalyticsDay = null;
  let lastAnalyticsToday = null;

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmtUsd = (v) => {
    const n = Number(v || 0);
    return `${n > 0 ? '+' : (n < 0 ? '-' : '')}$${Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  };
  const pnlCls = (v) => (Number(v || 0) > 0 ? 'text-emerald-400' : (Number(v || 0) < 0 ? 'text-red-400' : 'text-gray-300'));

  function switchCockpitSubtab(subtab) {
    const target = subtab === 'analytics' ? 'analytics' : 'live';
    window.activeCockpitSubtab = target;
    if (target !== 'analytics') analyticsGate.invalidate();

    const livePane = $('cockpit-subtab-live');
    const anPane = $('cockpit-subtab-analytics');
    const btnLive = $('ck-subtab-btn-live');
    const btnAn = $('ck-subtab-btn-analytics');

    if (livePane) livePane.classList.toggle('hidden', target !== 'live');
    if (anPane) anPane.classList.toggle('hidden', target !== 'analytics');

    if (btnLive) {
      btnLive.className = target === 'live'
        ? 'px-3 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition'
        : 'px-3 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    }
    if (btnAn) {
      btnAn.className = target === 'analytics'
        ? 'px-3 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition'
        : 'px-3 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    }

    if (target === 'live' && typeof chart !== 'undefined' && chart) {
      const container = $('chart-container');
      if (container && container.clientWidth > 0) {
        chart.applyOptions({ width: container.clientWidth });
      }
    } else if (target === 'analytics') {
      loadCockpitAnalytics();
    }
  }

  function renderDiagnosis(d) {
    const diag = d.signal_diagnosis || {};
    const el = $('ck-an-diagnosis-body');
    if (!el) return;

    const badge = diag.shield_block
      ? `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-950 text-amber-300 border border-amber-800">${esc(diag.shield_block.code)}</span>`
      : `<span class="text-[10px] font-bold px-1.5 py-0.5 rounded bg-blue-950 text-blue-300 border border-blue-800">${esc(diag.stage_code || '--')}</span>`;

    const stepsHtml = (diag.steps || []).map((st) => `
      <div class="flex items-start gap-2 bg-dark-950 border ${st.ok ? 'border-emerald-800/70' : 'border-gray-800'} rounded p-2">
        <span class="text-xs font-bold ${st.ok ? 'text-emerald-400' : 'text-gray-500'} mt-0.5">${st.ok ? '✓' : '○'}</span>
        <div class="min-w-0 flex-1">
          <div class="text-[11px] font-bold text-gray-200">${esc(st.title)}</div>
          <div class="text-[10px] text-gray-400">${esc(st.detail)}</div>
        </div>
      </div>
    `).join('');

    const bsl = diag.nearest_bsl;
    const ssl = diag.nearest_ssl;
    const liqHtml = `
      <div class="grid grid-cols-2 gap-2 text-[11px] font-num">
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">En Yakın Tepe (BSL)</div>
          <div class="font-bold text-emerald-400 mt-0.5">${bsl ? esc(bsl.price) : '--'}</div>
          <div class="text-[10px] text-gray-400">${bsl ? `+${esc(bsl.distance)} (+${esc(bsl.distance_atr)} ATR)` : 'Yok'}</div>
        </div>
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">En Yakın Dip (SSL)</div>
          <div class="font-bold text-red-400 mt-0.5">${ssl ? esc(ssl.price) : '--'}</div>
          <div class="text-[10px] text-gray-400">${ssl ? `-${esc(ssl.distance)} (-${esc(ssl.distance_atr)} ATR)` : 'Yok'}</div>
        </div>
      </div>
    `;

    el.innerHTML = `
      <div class="flex items-center justify-between gap-2 pb-2 border-b border-gray-800/80">
        <span class="text-[11px] text-gray-300 font-semibold">${esc(diag.stage_label || 'Durum analiz ediliyor')}</span>
        ${badge}
      </div>
      <div class="text-[11px] text-blue-300 bg-blue-950/30 border border-blue-900/60 rounded p-2">${esc(diag.trigger_note || '')}</div>
      ${liqHtml}
      <div class="space-y-1.5">${stepsHtml || '<div class="text-[11px] text-gray-500">H1 bar verisi bekleniyor...</div>'}</div>
      <div class="pt-1.5 border-t border-gray-800/70 flex items-center justify-between text-[10px] text-gray-400 font-num">
        <span>Kapanmış H1 akışı</span>
        <span>Sonraki H1 kapanışı: <strong class="text-gray-200">${esc(diag.next_h1_close_min ?? '--')} dk</strong></span>
      </div>
    `;
  }

  function renderMarket(d) {
    const m = d.market_character || {};
    const el = $('ck-an-market-body');
    if (!el) return;
    if (!m.has_data) {
      el.innerHTML = '<div class="text-xs text-gray-500 py-4 text-center">Piyasa röntgeni için H1 barları bekleniyor...</div>';
      return;
    }
    const newsHtml = (m.upcoming_news || []).length
      ? (m.upcoming_news || []).map((n) => `
          <div class="flex items-center justify-between text-[10px] bg-dark-950 border border-gray-800 rounded px-2 py-1">
            <span class="text-gray-200 truncate">${esc(n.currency)} · ${esc(n.title)}</span>
            <span class="font-num text-amber-300 shrink-0 ml-2">${esc(n.impact || '')} · ${esc(n.minutes_remaining ?? '--')} dk</span>
          </div>`).join('')
      : '<div class="text-[10px] text-gray-500">Önümüzdeki 24 saatte kayıtlı kritik haber yok.</div>';

    el.innerHTML = `
      <div class="grid grid-cols-2 gap-2 text-[11px]">
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">Volatilite (ATR Oranı)</div>
          <div class="font-bold text-gray-100 mt-0.5">${esc(m.volatility_label)}</div>
          <div class="text-[10px] text-gray-400 font-num">${esc(m.atr_ratio)}x medyan · ATR14: ${esc(m.atr14)}</div>
        </div>
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">Yön Verimliliği (24s)</div>
          <div class="font-bold text-gray-100 mt-0.5">${esc(m.trend_label)}</div>
          <div class="text-[10px] text-gray-400 font-num">ER: ${esc(m.efficiency_24h)} · RSI: ${esc(m.rsi14 ?? '--')}</div>
        </div>
      </div>
      <div class="bg-dark-950 border border-gray-800 rounded p-2.5 space-y-1.5">
        <div class="flex items-center justify-between text-[10px] text-gray-400 font-num">
          <span>Son ${esc(m.bars_count)} H1 Bant Konumu</span>
          <span class="text-gray-200 font-bold">%${esc(m.range_pos_pct)}</span>
        </div>
        <div class="w-full h-1.5 bg-gray-800 rounded overflow-hidden">
          <div class="h-1.5 bg-blue-500 rounded" style="width:${Math.max(0, Math.min(100, Number(m.range_pos_pct || 0)))}%"></div>
        </div>
        <div class="flex justify-between text-[10px] text-gray-500 font-num">
          <span>Dip: ${esc(m.range_low)}</span>
          <span>${m.hmm_regime ? `HMM: ${esc(m.hmm_regime)}` : ''}</span>
          <span>Tepe: ${esc(m.range_high)}</span>
        </div>
      </div>
      <div class="space-y-1">
        <div class="text-[10px] text-gray-400 font-bold uppercase">Yaklaşan 24s Takvim</div>
        ${newsHtml}
      </div>
    `;
  }

  function renderExpectancy(d) {
    const ex = d.expectancy_profile || {};
    const base = ex.baseline_run35 || {};
    const lAll = ex.live_30d_all || {};
    const lSym = ex.live_30d_symbol || {};
    const openSym = ex.open_positions_symbol || [];
    const el = $('ck-an-expectancy-body');
    if (!el) return;

    const openHtml = openSym.length
      ? openSym.map((p) => `
          <div class="flex items-center justify-between text-[10px] bg-blue-950/30 border border-blue-900/60 rounded px-2 py-1.5 font-num">
            <span>Açık #${esc(p.id)} (${esc(p.direction)}) · ${esc(p.holding_hours)}s</span>
            <span class="${pnlCls(p.pnl)} font-bold">${fmtUsd(p.pnl)}</span>
          </div>`).join('')
      : '<div class="text-[10px] text-gray-500">Bu paritede şu an açık pozisyon yok.</div>';

    el.innerHTML = `
      <div class="grid grid-cols-2 gap-2 text-[11px] font-num">
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">1R Risk (%${esc(ex.risk_pct)})</div>
          <div class="text-sm font-black text-red-400 mt-0.5">${fmtUsd(-Math.abs(ex.risk_1r_usd || 0))}</div>
          <div class="text-[10px] text-gray-500">SL gerçekleşirse</div>
        </div>
        <div class="bg-dark-950 border border-gray-800 rounded p-2">
          <div class="text-[9px] text-gray-500 uppercase">2R Hedef (TP1)</div>
          <div class="text-sm font-black text-emerald-400 mt-0.5">${fmtUsd(ex.target_2r_usd)}</div>
          <div class="text-[10px] text-gray-500">1:2.0R tam kapanış</div>
        </div>
      </div>
      <div class="bg-dark-950 border border-gray-800 rounded p-2.5 text-[11px] space-y-1.5">
        <div class="flex items-center justify-between text-[10px] text-blue-300 font-bold">
          <span>${esc(base.label || 'Run 35 Referans')}</span>
          <span class="font-num">${esc(base.trades_count)} işlem</span>
        </div>
        <div class="grid grid-cols-3 gap-1.5 text-center font-num text-[10px]">
          <div class="bg-dark-900 rounded p-1.5 border border-gray-800/70"><div class="text-gray-500">Kazanma</div><div class="font-bold text-gray-100">%${esc(base.win_rate_pct)}</div></div>
          <div class="bg-dark-900 rounded p-1.5 border border-gray-800/70"><div class="text-gray-500">Ort. E[R]</div><div class="font-bold text-emerald-400">+${esc(base.expected_r)}R</div></div>
          <div class="bg-dark-900 rounded p-1.5 border border-gray-800/70"><div class="text-gray-500">Medyan Süre</div><div class="font-bold text-gray-100">${esc(base.median_hold_hours)}s</div></div>
        </div>
        <div class="text-[10px] text-gray-400">Beklenen sıklık: Sepet ~${esc(base.freq_basket_per_month)}/ay · Parite ~${esc(base.freq_symbol_per_month)}/ay</div>
      </div>
      <div class="bg-dark-950 border border-gray-800 rounded p-2 text-[10px] space-y-1 font-num">
        <div class="flex justify-between text-gray-300">
          <span>Canlı Son 30g (Tümü):</span>
          <span>${esc(lAll.trades_count)} işlem · WR ${lAll.win_rate_pct !== null ? '%' + esc(lAll.win_rate_pct) : '--'} · ${fmtUsd(lAll.total_pnl)}</span>
        </div>
        <div class="flex justify-between text-gray-400">
          <span>Canlı Son 30g (${esc(d.symbol)}):</span>
          <span>${esc(lSym.trades_count)} işlem · ${lSym.avg_r !== null ? esc(lSym.avg_r) + 'R' : '--'} · ${lSym.median_hold_hours !== null ? esc(lSym.median_hold_hours) + 's' : '--'}</span>
        </div>
      </div>
      ${openHtml}
    `;
  }

  function renderAutopsy(d) {
    const aut = d.day_autopsy || {};
    const ov = aut.overall || {};
    const ss = aut.symbol_summary || {};
    const trades = aut.trades || [];
    const el = $('ck-an-autopsy-body');
    if (!el) return;

    const expReasons = Object.entries(ss.signal_expire_reasons || {})
      .map(([k, v]) => `${esc(k)}: ${esc(v)}`)
      .join(' · ');

    const rowsHtml = trades.length
      ? trades.map((t) => `
          <tr class="border-t border-gray-800/70 font-num text-[11px]">
            <td class="py-1.5 pr-2 font-bold text-gray-100">${esc(t.symbol)}</td>
            <td class="py-1.5 pr-2 ${t.direction === 'BUY' ? 'text-emerald-400' : 'text-red-400'} font-bold">${esc(t.direction)}</td>
            <td class="py-1.5 pr-2 text-gray-300">${esc(t.lot_size)}</td>
            <td class="py-1.5 pr-2 text-gray-300">${t.hold_hours !== null ? esc(t.hold_hours) + 's' : 'Açık'}</td>
            <td class="py-1.5 pr-2 ${pnlCls(t.r_multiple)}">${t.r_multiple !== null ? (t.r_multiple >= 0 ? '+' : '') + esc(t.r_multiple) + 'R' : '--'}</td>
            <td class="py-1.5 pr-2 font-bold ${pnlCls(t.pnl)}">${t.pnl !== null ? fmtUsd(t.pnl) : '--'}</td>
            <td class="py-1.5 text-gray-400">${esc(t.exit_reason || t.status)}</td>
          </tr>`).join('')
      : `<tr><td colspan="7" class="py-4 text-center text-xs text-gray-500">${esc(d.day)} gününde açılan veya kapanan işlem yok.</td></tr>`;

    el.innerHTML = `
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3 mb-3">
        <div class="bg-dark-950 border border-gray-800 rounded p-2.5 flex items-center justify-between text-xs">
          <div>
            <div class="text-[10px] text-gray-500 uppercase">Genel Gün (${esc(d.day)} · ${esc((d.day_boundary || '').toUpperCase())})</div>
            <div class="font-num font-bold text-gray-200 mt-0.5">${esc(ov.trades_closed)} kapandı (${esc(ov.win_count)}K/${esc(ov.loss_count)}Z) · ${esc(ov.signals_total)} sinyal</div>
          </div>
          <div class="text-base font-black font-num ${pnlCls(ov.realized_net)}">${fmtUsd(ov.realized_net)}</div>
        </div>
        <div class="bg-dark-950 border border-gray-800 rounded p-2.5 flex items-center justify-between text-xs">
          <div>
            <div class="text-[10px] text-gray-500 uppercase">${esc(ss.symbol)} Özeti</div>
            <div class="font-num font-bold text-gray-200 mt-0.5">${esc(ss.trades_closed)} kapandı · ${esc(ss.signals_total)} sinyal${expReasons ? ' · ' + expReasons : ''}</div>
          </div>
          <div class="text-base font-black font-num ${pnlCls(ss.realized_net)}">${fmtUsd(ss.realized_net)}</div>
        </div>
      </div>
      <div class="overflow-x-auto">
        <table class="w-full text-left border-collapse">
          <thead>
            <tr class="text-[10px] uppercase text-gray-500 border-b border-gray-800">
              <th class="py-1.5 pr-2">Parite</th><th class="py-1.5 pr-2">Yön</th><th class="py-1.5 pr-2">Lot</th>
              <th class="py-1.5 pr-2">Süre</th><th class="py-1.5 pr-2">R</th><th class="py-1.5 pr-2">PnL</th><th class="py-1.5">Çıkış</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    `;
  }

  async function loadCockpitAnalytics(dayOverride) {
    const sym = typeof currentSymbol !== 'undefined' && currentSymbol ? currentSymbol : 'EURUSD';
    const dayToUse = dayOverride !== undefined ? dayOverride : selectedAnalyticsDay;
    const ticket = analyticsGate.begin(JSON.stringify([sym, dayToUse]));
    const qs = new URLSearchParams({ symbol: sym });
    if (dayToUse) qs.set('day', dayToUse);

    try {
      const res = await fetch(`/api/v1/cockpit/analytics?${qs.toString()}`, { signal: ticket.signal });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const d = await res.json();
      if (!analyticsGate.current(ticket)
          || (typeof currentSymbol !== 'undefined' && currentSymbol && currentSymbol !== sym)) return;

      lastAnalyticsToday = d.today;
      selectedAnalyticsDay = d.is_today ? null : d.day;

      const symEl = $('ck-an-symbol');
      if (symEl) symEl.innerText = d.symbol;

      const dp = $('ck-an-date-picker');
      if (dp) {
        dp.max = d.today;
        dp.value = d.day;
      }
      const nextBtn = $('ck-an-next-btn');
      if (nextBtn) {
        nextBtn.disabled = !d.can_go_next;
        nextBtn.classList.toggle('opacity-40', !d.can_go_next);
        nextBtn.classList.toggle('cursor-not-allowed', !d.can_go_next);
      }
      const todayBtn = $('ck-an-today-btn');
      if (todayBtn) todayBtn.classList.toggle('hidden', !!d.is_today);

      renderDiagnosis(d);
      renderMarket(d);
      renderExpectancy(d);
      renderAutopsy(d);
    } catch (e) {
      if (!analyticsGate.current(ticket) || e.name === 'AbortError') return;
      console.error('Cockpit analytics error:', e);
    }
  }

  function shiftCockpitAnalyticsDay(deltaDays) {
    const dp = $('ck-an-date-picker');
    const base = (dp && dp.value) || selectedAnalyticsDay || lastAnalyticsToday;
    if (!base) return;
    const dt = new Date(`${base}T00:00:00Z`);
    dt.setUTCDate(dt.getUTCDate() + deltaDays);
    const nextStr = dt.toISOString().slice(0, 10);
    if (lastAnalyticsToday && nextStr > lastAnalyticsToday) return;
    selectedAnalyticsDay = nextStr === lastAnalyticsToday ? null : nextStr;
    loadCockpitAnalytics(nextStr);
  }

  function onCockpitAnalyticsDateChange(val) {
    if (!val) return;
    if (lastAnalyticsToday && val > lastAnalyticsToday) val = lastAnalyticsToday;
    selectedAnalyticsDay = val === lastAnalyticsToday ? null : val;
    loadCockpitAnalytics(val);
  }

  function resetCockpitAnalyticsToday() {
    selectedAnalyticsDay = null;
    loadCockpitAnalytics(null);
  }

  window.switchCockpitSubtab = switchCockpitSubtab;
  window.loadCockpitAnalytics = loadCockpitAnalytics;
  window.shiftCockpitAnalyticsDay = shiftCockpitAnalyticsDay;
  window.onCockpitAnalyticsDateChange = onCockpitAnalyticsDateChange;
  window.resetCockpitAnalyticsToday = resetCockpitAnalyticsToday;
  window.isCockpitAnalyticsViewingToday = () => selectedAnalyticsDay === null;
})();
