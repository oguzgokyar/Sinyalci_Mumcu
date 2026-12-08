// ui/signals/signals_inspector.js — Sağ alt: Sinyal Yapısı & Strateji Teşhisi + Emir/Risk/Değerlendirme Kartları
(function () {
  const S = () => window.SignalsState;

  function renderTag(t) {
    const cls = t.tone === 'warn'
      ? 'bg-amber-950/70 border-amber-700/80 text-amber-200'
      : (t.tone === 'ok'
        ? 'bg-emerald-950/70 border-emerald-700/80 text-emerald-200'
        : 'bg-blue-950/70 border-blue-700/80 text-blue-200');
    return `<span class="inline-flex items-center text-[10px] font-bold px-2 py-0.5 rounded border ${cls}" title="${S().esc(t.detail || '')}">${S().esc(t.text)}</span>`;
  }

  function stepRow(ok, title, desc) {
    return `
      <div class="flex items-start gap-2 bg-dark-950 border ${ok ? 'border-emerald-800/60' : 'border-gray-800'} rounded p-2">
        <span class="text-xs font-bold ${ok ? 'text-emerald-400' : 'text-gray-500'} mt-0.5">${ok ? '✓' : '○'}</span>
        <div class="min-w-0 flex-1">
          <div class="text-[11px] font-bold text-gray-200">${S().esc(title)}</div>
          <div class="text-[10px] text-gray-400 font-num">${S().esc(desc)}</div>
        </div>
      </div>`;
  }

  function renderStructureCard(d) {
    const el = document.getElementById('sig-structure-body');
    if (!el) return;
    const st = S();
    const sym = d.symbol;
    const geom = d.structure;
    const rad = d.radar;
    const diag = d.diagnostics || {};
    const tagsHtml = (diag.tags || []).length
      ? `<div class="flex flex-wrap gap-1.5 pt-1">${diag.tags.map(renderTag).join('')}</div>`
      : '';

    if (geom && geom.strategy_core === 'sweep_reversal') {
      const fvgRange = `${st.fmtPrice(geom.fvg_bottom, sym)} – ${st.fmtPrice(geom.fvg_top, sym)}`;
      el.innerHTML = `
        <div class="space-y-1.5">
          ${stepRow(true, '1. Likidite Süpürme (Sweep)', `${st.fmtTsi(geom.sweep_time)} · Seviye ${st.fmtPrice(geom.swept_level, sym)} → Fitil ${st.fmtPrice(geom.sweep_extreme, sym)} (${geom.sweep_depth_atr ?? '-'}× ATR)`)}
          ${stepRow(true, '2. Yapı Kırılımı (CHoCH)', `${st.fmtTsi(geom.choch_time)} · Kırılan ${st.fmtPrice(geom.choch_level, sym)} (${geom.bars_to_choch} mum sonra)`)}
          ${stepRow(true, '3. Bacak FVG Dengesizliği', `${fvgRange} (Genişlik ${geom.fvg_gap_atr ?? '-'}× ATR · Kovalama ${geom.chase_atr ?? 0}× ATR)`)}
          ${stepRow(true, '4. Yapısal SL & R Bandı', `SL ${st.fmtPrice(geom.structural_sl, sym)} · ${diag.sl_atr_ratio ?? geom.sl_atr_ratio ?? '-'}× ATR (ATR14: ${st.fmtPrice(geom.atr14, sym)})`)}
        </div>
        ${tagsHtml}`;
      return;
    }

    if (geom && geom.strategy_core === 'legacy') {
      el.innerHTML = `
        <div class="space-y-1.5">
          ${stepRow(true, 'Eski Strateji (Legacy 50 SMA + OB)', d.signal ? d.signal.reason : '')}
          ${geom.ob_bottom != null ? stepRow(true, 'Order Block Bölgesi', `${st.fmtPrice(geom.ob_bottom, sym)} – ${st.fmtPrice(geom.ob_top, sym)} (MT ${st.fmtPrice(geom.ob_mt, sym)})`) : ''}
        </div>
        ${tagsHtml}`;
      return;
    }

    if (rad) {
      const ps = rad.pending_sweep;
      const bsl = rad.nearest_bsl;
      const ssl = rad.nearest_ssl;
      el.innerHTML = `
        <div class="space-y-1.5">
          ${stepRow(Boolean(ps), '1. Likidite Süpürme (Sweep)', ps
            ? `${ps.direction} · ${st.fmtTsi(ps.sweep_time)} @ ${st.fmtPrice(ps.swept_level, sym)} (fitil ${st.fmtPrice(ps.sweep_extreme, sym)})`
            : 'Son 12 kapalı H1 mumunda yeni sweep yok')}
          ${stepRow(false, '2. Beklenen CHoCH Kırılımı', ps && ps.needed_choch_level != null
            ? `Kapanış seviyesi: ${st.fmtPrice(ps.needed_choch_level, sym)} (kalan pencere: ${ps.bars_left} mum)`
            : 'Önce geçerli bir likidite süpürmesi bekleniyor')}
          <div class="grid grid-cols-2 gap-2 text-[11px] font-num pt-1">
            <div class="bg-dark-950 border border-gray-800 rounded p-2">
              <div class="text-[9px] text-gray-500 uppercase">En Yakın Tepe (BSL)</div>
              <div class="font-bold text-emerald-400">${bsl ? st.fmtPrice(bsl.price, sym) : '--'}</div>
              <div class="text-[10px] text-gray-400">${bsl ? `+${bsl.distance_atr} ATR` : 'Yok'}</div>
            </div>
            <div class="bg-dark-950 border border-gray-800 rounded p-2">
              <div class="text-[9px] text-gray-500 uppercase">En Yakın Dip (SSL)</div>
              <div class="font-bold text-red-400">${ssl ? st.fmtPrice(ssl.price, sym) : '--'}</div>
              <div class="text-[10px] text-gray-400">${ssl ? `-${ssl.distance_atr} ATR` : 'Yok'}</div>
            </div>
          </div>
        </div>`;
      return;
    }

    el.innerHTML = '<div class="text-xs text-gray-500">Bu kayıt için yapısal anatomi verisi bulunamadı.</div>';
  }

  function renderMetricsCard(d) {
    const el = document.getElementById('sig-metrics-body');
    if (!el) return;
    const st = S();
    const sym = d.symbol;
    const lv = d.levels || {};
    const sig = d.signal;
    const tr = d.trade;
    const diag = d.diagnostics || {};

    if (!sig && d.radar) {
      el.innerHTML = `
        <div class="bg-dark-950 border border-gray-800 rounded p-3 text-xs space-y-2">
          <div class="flex justify-between font-num">
            <span class="text-gray-400">Canlı Fiyat:</span>
            <span class="font-black text-cyan-300">${d.live_price ? st.fmtPrice(d.live_price, sym) : '--'}</span>
          </div>
          <div class="flex justify-between font-num">
            <span class="text-gray-400">H1 ATR(14):</span>
            <span class="font-bold text-gray-200">${d.radar.atr14 != null ? st.fmtPrice(d.radar.atr14, sym) : '--'}</span>
          </div>
          <div class="text-[11px] text-gray-300 pt-1 border-t border-gray-800/80">${st.esc(d.radar.reason || '')}</div>
        </div>`;
      return;
    }

    const hasTp2 = d.has_tp2 !== false;
    const levelsGrid = `
      <div class="grid ${hasTp2 ? 'grid-cols-4' : 'grid-cols-3'} gap-2 bg-dark-950 border border-gray-800 rounded p-2.5 text-center font-num text-[11px]">
        <div><div class="text-[9px] text-gray-500 uppercase">Giriş</div><div class="font-bold text-blue-300">${st.fmtPrice(lv.entry, sym)}</div></div>
        <div><div class="text-[9px] text-gray-500 uppercase">SL (-1R)</div><div class="font-bold text-red-400">${st.fmtPrice(lv.sl, sym)}</div></div>
        <div><div class="text-[9px] text-gray-500 uppercase">TP1</div><div class="font-bold text-emerald-400">${st.fmtPrice(lv.tp1, sym)}</div></div>
        ${hasTp2 ? `<div><div class="text-[9px] text-gray-500 uppercase">TP2 (+4R)</div><div class="font-bold text-purple-300">${st.fmtPrice(lv.tp2, sym)}</div></div>` : ''}
      </div>`;

    let liveHtml = '';
    if (tr && tr.status === 'OPEN' && tr.live) {
      const lp = tr.live;
      const pnl = Number(lp.pnl || 0);
      const rLive = lp.max_risk_usd > 0 ? (pnl / lp.max_risk_usd).toFixed(2) : '0.00';
      const sliderPos = Math.max(3, Math.min(97, pnl >= 0
        ? 50 + Math.min(pnl / Math.max(1, lp.target_pnl_usd), 1) * 50
        : 50 - Math.min(Math.abs(pnl) / Math.max(1, lp.max_risk_usd), 1) * 50));
      liveHtml = `
        <div class="bg-dark-950 border border-gray-800 rounded p-2.5 space-y-2 text-xs font-num">
          <div class="flex items-center justify-between">
            <span class="text-gray-400">Canlı PnL (${lp.lot_size} lot · ${lp.holding_minutes} dk)</span>
            <span class="font-black ${pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}">${st.fmtUsd(pnl)} (${pnl >= 0 ? '+' : ''}${rLive}R)</span>
          </div>
          <div class="relative w-full h-2 rounded-full flex bg-gray-900 border border-gray-800">
            <div class="w-1/2 h-full rounded-l-full bg-red-600/50"></div>
            <div class="w-1/2 h-full rounded-r-full bg-emerald-500/50"></div>
            <div class="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 w-3 h-3 bg-white rounded-full" style="left:${sliderPos}%"></div>
          </div>
          <div class="flex justify-between text-[10px] text-gray-400">
            <span>SL mesafe: ${lp.distance_to_sl_pips}p</span>
            <span>Canlı: <b class="text-cyan-300">${st.fmtPrice(lp.current_price, sym)}</b></span>
            <span>TP1 mesafe: ${lp.distance_to_tp_pips}p</span>
          </div>
        </div>`;
    } else if (sig && sig.status === 'ACTIVE') {
      const rem = sig.expires_at ? st.fmtRemaining((new Date(sig.expires_at).getTime() - Date.now()) / 1000) : '--';
      liveHtml = `
        <div class="bg-dark-950 border border-gray-800 rounded p-2.5 flex flex-wrap items-center justify-between gap-2 text-xs font-num">
          <span>Kalan Ömür: <b class="text-amber-300">${rem}</b></span>
          <span>Kayma: <b class="text-blue-300">${Number(sig.drift_r || 0).toFixed(2)}R</b></span>
          <span>Canlı: <b class="text-cyan-300">${sig.live_price ? st.fmtPrice(sig.live_price, sym) : '--'}</b></span>
        </div>`;
    }

    const diagGrid = `
      <div class="grid grid-cols-3 gap-2 bg-dark-950 border border-gray-800 rounded p-2 text-center font-num text-[11px]">
        <div><div class="text-[9px] text-gray-500 uppercase">En İyi (MFE)</div><div class="font-bold text-emerald-400">${diag.mfe_r != null ? '+' + diag.mfe_r + 'R' : '--'}</div></div>
        <div><div class="text-[9px] text-gray-500 uppercase">En Kötü (MAE)</div><div class="font-bold text-red-400">${diag.mae_r != null ? '-' + diag.mae_r + 'R' : '--'}</div></div>
        <div><div class="text-[9px] text-gray-500 uppercase">FVG Retest</div><div class="font-bold text-gray-200">${diag.fvg_retested === true ? 'Evet' : (diag.fvg_retested === false ? 'Hayır' : '--')}</div></div>
      </div>`;

    let resultRow = '';
    const lotTxt = tr && tr.lot_size != null ? `${Number(tr.lot_size).toFixed(2)} lot` : '--';
    if (tr && tr.status === 'CLOSED') {
      const pnl = Number(tr.pnl || 0);
      resultRow = `
        <div class="bg-dark-950 border border-gray-800 rounded p-2.5 flex flex-wrap items-center justify-between gap-2 text-xs font-num">
          <span>Sonuç: <b class="text-gray-100">${st.esc(tr.exit_reason || 'KAPALI')}</b> · Çıkış ${st.fmtPrice(tr.exit_price, sym)} · Lot: <b class="text-blue-300">${lotTxt}</b></span>
          <span class="font-black ${pnl >= 0 ? 'text-emerald-400' : 'text-red-400'}">${st.fmtUsd(pnl)} (${tr.r_multiple != null ? (tr.r_multiple >= 0 ? '+' : '') + tr.r_multiple + 'R' : '--'})</span>
        </div>`;
    } else if (d.kind === 'bt_trade' && tr) {
      resultRow = `
        <div class="bg-dark-950 border border-gray-800 rounded p-2.5 flex items-center justify-between text-xs font-num">
          <span>Durum: <b class="text-amber-300">Dönem Sonu Açık</b></span>
          <span>Giriş Lotu: <b class="text-blue-300">${lotTxt}</b></span>
        </div>`;
    } else if (sig && sig.status !== 'ACTIVE' && !tr) {
      resultRow = `
        <div class="bg-dark-950 border border-gray-800 rounded p-2.5 flex items-center justify-between text-xs">
          <span>Durum: <b class="text-amber-300">${st.esc(sig.status)}</b></span>
          <span class="text-gray-400">${st.esc(sig.invalidation_label || 'İşleme dönmeden kapandı')}</span>
        </div>`;
    }

    const auditHtml = d.kind === 'bt_trade' && window.SignalsBtPanel
      ? window.SignalsBtPanel.renderAuditHtml(d)
      : '';
    const ctxHtml = d.kind === 'bt_trade' && window.SignalsEventContext
      ? window.SignalsEventContext.renderInspectorContext(d)
      : '';

    el.innerHTML = `<div class="space-y-2">${levelsGrid}${liveHtml}${diagGrid}${resultRow}${auditHtml}${ctxHtml}</div>`;
  }

  function renderHeader(d) {
    const titleEl = document.getElementById('sig-detail-title');
    const subEl = document.getElementById('sig-detail-subtitle');
    const actEl = document.getElementById('sig-detail-actions');
    const st = S();

    if (!d) return;
    const dir = d.signal ? d.signal.direction : (d.trade ? d.trade.direction : '');
    const strat = d.structure && d.structure.strategy_core === 'legacy' ? 'Legacy OB' : 'Sweep+CHoCH';
    if (titleEl) titleEl.innerText = `${d.symbol}${dir ? ' · ' + dir : ''}`;
    if (subEl) {
      let tag;
      if (d.kind === 'bt_trade') {
        const rm = d.run_meta || {};
        tag = `${rm.holdout_locked ? '🔒 ' : ''}BT #${rm.id} ${rm.experiment || ''}/${rm.arm || ''} · ${d.trade?.signal_uid || ('#' + d.trade?.id)}`;
      } else {
        tag = d.kind === 'open_order' ? `Açık Emir #${d.trade?.id}` : (d.kind === 'active_signal' ? `Aktif Sinyal ${d.signal?.signal_uid || ''}` : (d.kind === 'live_radar' ? 'Canlı Strateji İzleme' : `Geçmiş ${d.signal?.signal_uid || ''}`));
      }
      subEl.innerText = `${tag} · ${strat} · ${d.timeframe}`;
    }

    const tp2Btn = document.getElementById('sig-layer-tp2');
    const tp2Legend = document.getElementById('sig-legend-tp2');
    const showTp2 = d.has_tp2 !== false;
    if (tp2Btn) tp2Btn.classList.toggle('hidden', !showTp2);
    if (tp2Legend) tp2Legend.classList.toggle('hidden', !showTp2);

    const isBt = d.kind === 'bt_trade';
    ['sig-layer-news', 'sig-layer-sessions', 'sig-legend-news', 'sig-legend-sessions'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.classList.toggle('hidden', !isBt);
    });

    if (actEl) {
      let btns = '';
      if (d.kind === 'active_signal' && d.signal?.id) {
        btns += `<button type="button" onclick="SignalsPage.dismissSelected(${d.signal.id})" class="px-2.5 py-1 rounded bg-gray-800 hover:bg-gray-700 text-gray-200 text-xs font-semibold">Pas Geç</button>`;
        btns += `<button type="button" onclick="SignalsPage.executeSelected(${d.signal.id})" class="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold">Canlıda Aç</button>`;
      } else if (d.kind === 'open_order' && d.trade?.id) {
        btns += `<button type="button" onclick="SignalsPage.closeTrade(${d.trade.id})" class="px-2.5 py-1 rounded bg-red-900/80 hover:bg-red-800 border border-red-700 text-red-100 text-xs font-bold">Pozisyonu Kapat</button>`;
      }
      if (d.kind === 'bt_trade') {
        btns += `<button type="button" onclick="switchTab('btlab')" class="px-2.5 py-1 rounded bg-dark-950 hover:bg-gray-800 border border-gray-700 text-purple-300 text-xs">Lab ↗</button>`;
      } else {
        btns += `<button type="button" onclick="goToCockpitSymbol('${st.esc(d.symbol)}')" class="px-2.5 py-1 rounded bg-dark-950 hover:bg-gray-800 border border-gray-700 text-blue-300 text-xs">Kokpit ↗</button>`;
      }
      if (window.AppRouter) {
        btns += `<button type="button" id="sig-copy-link" onclick="AppRouter.copyLink(this)" title="Bu kaydın adresini kopyala" class="px-2.5 py-1 rounded bg-dark-950 hover:bg-gray-800 border border-gray-700 text-gray-300 text-xs">🔗 Linki kopyala</button>`;
      }
      actEl.innerHTML = btns;
    }

    // R3 Odak çipi yalnızca seviyesi olan kayıtlarda (canlı radarda odaklanacak kurulum yok)
    const focusBtn = document.getElementById('sig-layer-focus');
    const hasLevels = Boolean(d.signal && d.levels && d.levels.entry != null && d.kind !== 'live_radar');
    if (focusBtn) focusBtn.classList.toggle('hidden', !hasLevels);

    // Zaman dilimi & katman çiplerini güncelle
    ['H4', 'H1', 'M15'].forEach((t) => {
      const btn = document.getElementById(`sig-tf-${t}`);
      if (btn) {
        btn.className = t === st.tf
          ? 'px-2.5 py-1 rounded text-xs font-bold bg-blue-600 text-white'
          : 'px-2.5 py-1 rounded text-xs bg-gray-800 hover:bg-gray-700 text-gray-300';
      }
    });
    Object.entries(st.layers).forEach(([k, on]) => {
      const el = document.getElementById(`sig-layer-${k}`);
      if (el) {
        // `hidden` durumu korunmalı: bu döngü className'i tamamen yeniden yazıyor
        // ve aksi hâlde yukarıdaki TP2 gizlemesini (has_tp2=false) ezerdi.
        const wasHidden = el.classList.contains('hidden');
        el.className = on
          ? 'px-2 py-0.5 rounded text-[11px] font-bold bg-blue-950 text-blue-300 border border-blue-700'
          : 'px-2 py-0.5 rounded text-[11px] text-gray-500 bg-dark-950 border border-gray-800 hover:text-gray-300';
        if (wasHidden) el.classList.add('hidden');
      }
    });
  }

  function renderAll(detail) {
    renderHeader(detail);
    renderStructureCard(detail);
    renderMetricsCard(detail);
  }

  window.SignalsInspector = { renderAll, renderHeader, renderMetricsCard };
})();
