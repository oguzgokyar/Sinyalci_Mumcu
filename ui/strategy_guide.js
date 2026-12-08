// ui/strategy_guide.js — Strateji > Grafik alt sekmesi: Sweep+CHoCH canlı görsel rehberi
(function () {
  const SVG_NS = 'http://www.w3.org/2000/svg';
  window.activeStrategySubtab = window.activeStrategySubtab || 'summary';
  let currentMode = 'bull';
  let lastPipelineData = null;

  function esc(s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  }

  function svgEl(tag, attrs, text) {
    const n = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        n.setAttribute(k, String(v));
      }
    }
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }

  function drawCandle(svg, x, o, h, l, c, w) {
    const cw = w || 13;
    const isBull = c <= o;
    const col = isBull ? '#10b981' : '#f43f5e';
    const top = Math.min(o, c);
    const bot = Math.max(o, c);
    const bodyH = Math.max(3, bot - top);
    svg.appendChild(svgEl('line', { x1: x, y1: h, x2: x, y2: l, stroke: col, 'stroke-width': 2 }));
    svg.appendChild(svgEl('rect', {
      x: x - cw / 2, y: top, width: cw, height: bodyH,
      fill: col, rx: 2, stroke: col, 'stroke-width': 1,
    }));
  }

  function readGuideModel(data) {
    const p = (data && data.params) ? data.params : {};
    const sp = p.sweep_params || {};
    const sw = p.sweep_weights || {};
    const sh = p.shields || {};
    const wSweep = Number(sw.sweep_choch ?? 40);
    const wConfirm = Number(sw.confirm ?? 20);
    const wRBand = Number(sw.r_band ?? 25);
    const totalScore = wSweep + wConfirm + wRBand;
    const rMin = p.r_min_atr ?? 1.0;
    const rMax = p.r_max_atr ?? 4.5;
    const tpR = p.tp_r ?? 2.0;
    const dayBoundary = sh.day_boundary === 'broker'
      ? 'Broker 22:00 UTC'
      : (sh.day_boundary === 'utc' ? 'UTC 00:00' : 'TSİ 00:00');
    const watchlist = Array.isArray(p.watchlist) && p.watchlist.length
      ? p.watchlist
      : ['XAUUSD', 'EURUSD', 'GBPUSD', 'USDJPY', 'NAS100'];

    return {
      tf: p.timeframe || 'H1',
      core: p.strategy_core || 'sweep_reversal',
      entryMode: p.entry_mode || 'confirm',
      closedOnly: p.closed_only !== false,
      minScore: p.min_signal_score ?? 75,
      tpR,
      rMin,
      rMax,
      riskPct: p.risk_pct ?? 1.0,
      maxPos: p.max_open_positions ?? 5,
      cooldownMin: p.cooldown_min ?? 15,
      ddLimitPct: p.daily_dd_limit_pct ?? 3.0,
      swingK: sp.swing_k ?? 2,
      lookbackBars: sp.sweep_lookback_bars ?? 36,
      chochWin: sp.choch_window_bars ?? 8,
      setupAgeH1: sp.max_setup_age_h1 ?? 12,
      fvgGapAtr: sp.fvg_min_gap_atr ?? 0.3,
      slBufAtr: sp.sl_buffer_atr ?? 0.25,
      atrPeriod: sp.atr_period ?? 14,
      minBars: sp.min_bars ?? 40,
      wSweep,
      wConfirm,
      wRBand,
      totalScore,
      driftAtr: sh.feed_drift_atr ?? 0.25,
      barGraceMin: sh.bar_grace_min ?? 3,
      newsBefore: sh.news_before_min ?? 45,
      newsAfter: sh.news_after_min ?? 15,
      rolloverLabel: sh.rollover_label || '20:50–21:15 UTC',
      blockWeeklyOpen: sh.block_weekly_open !== false,
      blockHolidays: sh.block_holidays !== false,
      blockClosed: sh.block_closed_sessions !== false,
      dayBoundary,
      watchlist,
    };
  }

  function renderBull(svg, m) {
    for (let y = 50; y <= 290; y += 60) {
      svg.appendChild(svgEl('line', {
        x1: 18, y1: y, x2: 702, y2: y,
        stroke: '#1e293b', 'stroke-width': 1, 'stroke-dasharray': '3 4',
      }));
    }

    svg.appendChild(svgEl('rect', { x: 420, y: 58, width: 270, height: 136, fill: 'rgba(16,185,129,0.12)', rx: 4 }));
    svg.appendChild(svgEl('rect', { x: 420, y: 194, width: 270, height: 68, fill: 'rgba(244,63,94,0.10)', rx: 4 }));

    svg.appendChild(svgEl('text', { x: 656, y: 130, fill: '#10b981', 'font-size': 12, 'font-weight': 800 }, `+${m.tpR}R`));
    svg.appendChild(svgEl('text', { x: 660, y: 233, fill: '#f43f5e', 'font-size': 12, 'font-weight': 800 }, '−1R'));

    svg.appendChild(svgEl('rect', {
      x: 318, y: 210, width: 96, height: 18,
      fill: 'rgba(168,85,247,0.22)', stroke: '#a855f7', 'stroke-width': 1.2, 'stroke-dasharray': '3 2', rx: 2,
    }));
    svg.appendChild(svgEl('text', { x: 428, y: 223, fill: '#c084fc', 'font-size': 10.5, 'font-weight': 700 }, `3. FVG (≥ ${m.fvgGapAtr} ATR)`));

    svg.appendChild(svgEl('line', { x1: 90, y1: 240, x2: 312, y2: 240, stroke: '#f59e0b', 'stroke-width': 1.5, 'stroke-dasharray': '5 3' }));
    svg.appendChild(svgEl('text', { x: 44, y: 256, fill: '#f59e0b', 'font-size': 10.5, 'font-weight': 700 }, `Swing Dip (≤ ${m.lookbackBars} mum)`));

    svg.appendChild(svgEl('line', { x1: 205, y1: 204, x2: 416, y2: 204, stroke: '#38bdf8', 'stroke-width': 1.5, 'stroke-dasharray': '5 3' }));
    svg.appendChild(svgEl('text', { x: 130, y: 182, fill: '#38bdf8', 'font-size': 10.5, 'font-weight': 700 }, 'Son Onaylı Swing Tepe'));

    svg.appendChild(svgEl('line', { x1: 270, y1: 262, x2: 690, y2: 262, stroke: '#f43f5e', 'stroke-width': 1.8 }));
    svg.appendChild(svgEl('text', { x: 428, y: 278, fill: '#f43f5e', 'font-size': 10.5, 'font-weight': 700 }, `SL = Fitil − ${m.slBufAtr} ATR (${m.rMin}–${m.rMax} ATR)`));

    svg.appendChild(svgEl('line', { x1: 392, y1: 194, x2: 690, y2: 194, stroke: '#38bdf8', 'stroke-width': 1.8 }));
    svg.appendChild(svgEl('text', { x: 492, y: 187, fill: '#38bdf8', 'font-size': 11, 'font-weight': 700 }, `4. GİRİŞ (${m.entryMode}: Canlı Mid)`));

    svg.appendChild(svgEl('line', { x1: 420, y1: 58, x2: 690, y2: 58, stroke: '#10b981', 'stroke-width': 2 }));
    svg.appendChild(svgEl('text', { x: 492, y: 50, fill: '#10b981', 'font-size': 11, 'font-weight': 700 }, `5. TP1 = 1:${m.tpR} R (Tam Kapanış)`));

    const candles = [
      [52, 196, 186, 212, 206],
      [86, 206, 200, 226, 220],
      [120, 220, 214, 240, 228],
      [154, 228, 212, 232, 218],
      [188, 218, 210, 224, 215],
      [222, 215, 204, 224, 220],
      [256, 220, 216, 236, 232],
      [290, 232, 228, 253, 235],
      [324, 235, 228, 239, 230],
      [358, 230, 208, 233, 212],
      [392, 208, 190, 210, 194],
      [452, 194, 158, 196, 162],
      [488, 162, 124, 166, 128],
      [524, 128, 92, 132, 96],
      [560, 96, 58, 100, 62],
    ];
    candles.forEach((c) => drawCandle(svg, c[0], c[1], c[2], c[3], c[4]));

    svg.appendChild(svgEl('circle', { cx: 290, cy: 253, r: 6, fill: 'none', stroke: '#f59e0b', 'stroke-width': 2 }));
    svg.appendChild(svgEl('text', { x: 185, y: 274, fill: '#f59e0b', 'font-size': 10.5, 'font-weight': 700 }, '1. SWEEP (Fitil + Geri Kapanış)'));

    svg.appendChild(svgEl('circle', { cx: 392, cy: 194, r: 3.5, fill: '#38bdf8', stroke: '#0f172a', 'stroke-width': 1.2 }));
    svg.appendChild(svgEl('text', { x: 245, y: 164, fill: '#38bdf8', 'font-size': 10.5, 'font-weight': 700 }, `2. CHoCH Kapanışı (≤ ${m.chochWin} mum)`));
  }

  function renderBear(svg, m) {
    for (let y = 50; y <= 290; y += 60) {
      svg.appendChild(svgEl('line', {
        x1: 18, y1: y, x2: 702, y2: y,
        stroke: '#1e293b', 'stroke-width': 1, 'stroke-dasharray': '3 4',
      }));
    }

    svg.appendChild(svgEl('rect', { x: 420, y: 50, width: 270, height: 68, fill: 'rgba(244,63,94,0.10)', rx: 4 }));
    svg.appendChild(svgEl('rect', { x: 420, y: 118, width: 270, height: 136, fill: 'rgba(16,185,129,0.12)', rx: 4 }));

    svg.appendChild(svgEl('text', { x: 660, y: 88, fill: '#f43f5e', 'font-size': 12, 'font-weight': 800 }, '−1R'));
    svg.appendChild(svgEl('text', { x: 656, y: 190, fill: '#10b981', 'font-size': 12, 'font-weight': 800 }, `+${m.tpR}R`));

    svg.appendChild(svgEl('rect', {
      x: 318, y: 84, width: 96, height: 18,
      fill: 'rgba(168,85,247,0.22)', stroke: '#a855f7', 'stroke-width': 1.2, 'stroke-dasharray': '3 2', rx: 2,
    }));
    svg.appendChild(svgEl('text', { x: 428, y: 97, fill: '#c084fc', 'font-size': 10.5, 'font-weight': 700 }, `3. FVG (≥ ${m.fvgGapAtr} ATR)`));

    svg.appendChild(svgEl('line', { x1: 90, y1: 72, x2: 312, y2: 72, stroke: '#f59e0b', 'stroke-width': 1.5, 'stroke-dasharray': '5 3' }));
    svg.appendChild(svgEl('text', { x: 44, y: 63, fill: '#f59e0b', 'font-size': 10.5, 'font-weight': 700 }, `Swing Tepe (≤ ${m.lookbackBars} mum)`));

    svg.appendChild(svgEl('line', { x1: 205, y1: 108, x2: 416, y2: 108, stroke: '#38bdf8', 'stroke-width': 1.5, 'stroke-dasharray': '5 3' }));
    svg.appendChild(svgEl('text', { x: 130, y: 136, fill: '#38bdf8', 'font-size': 10.5, 'font-weight': 700 }, 'Son Onaylı Swing Dip'));

    svg.appendChild(svgEl('line', { x1: 270, y1: 50, x2: 690, y2: 50, stroke: '#f43f5e', 'stroke-width': 1.8 }));
    svg.appendChild(svgEl('text', { x: 428, y: 40, fill: '#f43f5e', 'font-size': 10.5, 'font-weight': 700 }, `SL = Fitil + ${m.slBufAtr} ATR (${m.rMin}–${m.rMax} ATR)`));

    svg.appendChild(svgEl('line', { x1: 392, y1: 118, x2: 690, y2: 118, stroke: '#38bdf8', 'stroke-width': 1.8 }));
    svg.appendChild(svgEl('text', { x: 492, y: 132, fill: '#38bdf8', 'font-size': 11, 'font-weight': 700 }, `4. GİRİŞ (${m.entryMode}: Canlı Mid)`));

    svg.appendChild(svgEl('line', { x1: 420, y1: 254, x2: 690, y2: 254, stroke: '#10b981', 'stroke-width': 2 }));
    svg.appendChild(svgEl('text', { x: 492, y: 270, fill: '#10b981', 'font-size': 11, 'font-weight': 700 }, `5. TP1 = 1:${m.tpR} R (Tam Kapanış)`));

    const candles = [
      [52, 116, 100, 126, 106],
      [86, 106, 86, 112, 92],
      [120, 92, 72, 98, 84],
      [154, 84, 80, 100, 94],
      [188, 94, 88, 102, 97],
      [222, 97, 88, 108, 92],
      [256, 92, 76, 96, 80],
      [290, 80, 59, 84, 77],
      [324, 77, 73, 84, 82],
      [358, 82, 79, 104, 100],
      [392, 104, 102, 122, 118],
      [452, 118, 116, 154, 150],
      [488, 150, 146, 188, 184],
      [524, 184, 180, 220, 216],
      [560, 216, 212, 254, 248],
    ];
    candles.forEach((c) => drawCandle(svg, c[0], c[1], c[2], c[3], c[4]));

    svg.appendChild(svgEl('circle', { cx: 290, cy: 59, r: 6, fill: 'none', stroke: '#f59e0b', 'stroke-width': 2 }));
    svg.appendChild(svgEl('text', { x: 185, y: 42, fill: '#f59e0b', 'font-size': 10.5, 'font-weight': 700 }, '1. SWEEP (Fitil + Geri Kapanış)'));

    svg.appendChild(svgEl('circle', { cx: 392, cy: 118, r: 3.5, fill: '#38bdf8', stroke: '#0f172a', 'stroke-width': 1.2 }));
    svg.appendChild(svgEl('text', { x: 245, y: 154, fill: '#38bdf8', 'font-size': 10.5, 'font-weight': 700 }, `2. CHoCH Kapanışı (≤ ${m.chochWin} mum)`));
  }

  function renderSvgChart() {
    const svg = document.getElementById('strat-guide-svg');
    if (!svg) return;
    svg.innerHTML = '';
    const m = readGuideModel(lastPipelineData);
    const heading = document.getElementById('strat-guide-chart-heading');
    if (heading) {
      heading.textContent = currentMode === 'bull'
        ? '1. Kurulum Anatomisi — Alış (Likidite Süpürme + Dönüş)'
        : '1. Kurulum Anatomisi — Satış (Likidite Süpürme + Dönüş)';
    }
    const btnBull = document.getElementById('strat-guide-btn-bull');
    const btnBear = document.getElementById('strat-guide-btn-bear');
    if (btnBull) {
      btnBull.className = currentMode === 'bull'
        ? 'px-3 py-1 rounded text-xs font-bold bg-emerald-600 text-white transition'
        : 'px-3 py-1 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    }
    if (btnBear) {
      btnBear.className = currentMode === 'bear'
        ? 'px-3 py-1 rounded text-xs font-bold bg-rose-600 text-white transition'
        : 'px-3 py-1 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    }
    if (currentMode === 'bull') renderBull(svg, m);
    else renderBear(svg, m);
  }

  function renderStrategyGuide(data) {
    if (data) lastPipelineData = data;
    const root = document.getElementById('strat-subtab-guide');
    if (!root) return;
    const m = readGuideModel(lastPipelineData);
    const coreLabel = m.core === 'sweep_reversal' ? 'Sweep + CHoCH' : esc(m.core);
    const calParts = [];
    if (m.blockHolidays) calParts.push('Tatil');
    if (m.blockClosed) calParts.push('Hafta sonu');
    if (m.blockWeeklyOpen) calParts.push('Paz 17–19 NY');
    const calText = calParts.length ? calParts.join(' · ') : 'Yalnızca rollover';

    root.innerHTML = `
      <div class="bg-dark-900 border border-gray-800 rounded p-4 shadow-xl space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2 border-b border-gray-800 pb-2.5">
          <div>
            <h2 class="text-sm font-bold text-gray-100">Sinyalci Mumcu — ${coreLabel} Strateji Grafiği</h2>
            <p class="text-[11px] text-gray-400 mt-0.5">
              ${esc(m.tf)} ${m.closedOnly ? 'kapanmış mumlar' : 'mumlar'} · ${m.watchlist.length} Parite (${esc(m.watchlist.join(', '))}) · Giriş Eşiği: <span class="text-gray-200 font-num font-semibold">${esc(m.minScore)}/100</span>
            </p>
          </div>
          <div class="inline-flex gap-1 bg-dark-950 border border-gray-800 rounded p-1">
            <button id="strat-guide-btn-bull" type="button" onclick="setStrategyGuideMode('bull')" class="px-3 py-1 rounded text-xs font-bold bg-emerald-600 text-white transition">Alış (BULL)</button>
            <button id="strat-guide-btn-bear" type="button" onclick="setStrategyGuideMode('bear')" class="px-3 py-1 rounded text-xs font-semibold text-gray-400 hover:text-white transition">Satış (BEAR)</button>
          </div>
        </div>

        <div class="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-[11px] uppercase tracking-wider text-gray-400 font-bold">
          <span id="strat-guide-chart-heading">1. Kurulum Anatomisi — Alış (Likidite Süpürme + Dönüş)</span>
          <span class="text-emerald-400 font-num whitespace-nowrap">Puan: ${esc(m.totalScore)} / 100 · R:R = 1:${esc(m.tpR)}</span>
        </div>

        <div class="w-full overflow-hidden rounded-lg border border-gray-800 bg-dark-950">
          <svg id="strat-guide-svg" viewBox="0 0 720 315" xmlns="http://www.w3.org/2000/svg" class="block w-full h-auto"></svg>
        </div>

        <div class="flex flex-wrap gap-3 text-[11px] text-gray-400">
          <span class="inline-flex items-center gap-1.5"><i class="w-2.5 h-2.5 rounded-sm inline-block bg-amber-500"></i>Swing Likidite &amp; Sweep</span>
          <span class="inline-flex items-center gap-1.5"><i class="w-2.5 h-2.5 rounded-sm inline-block bg-sky-400"></i>CHoCH Kırılımı &amp; Giriş</span>
          <span class="inline-flex items-center gap-1.5"><i class="w-2.5 h-2.5 rounded-sm inline-block bg-purple-500"></i>FVG Boşluğu (≥ ${esc(m.fvgGapAtr)} ATR)</span>
          <span class="inline-flex items-center gap-1.5"><i class="w-2.5 h-2.5 rounded-sm inline-block bg-rose-500"></i>Yapısal SL (${esc(m.rMin)}–${esc(m.rMax)} ATR)</span>
          <span class="inline-flex items-center gap-1.5"><i class="w-2.5 h-2.5 rounded-sm inline-block bg-emerald-500"></i>TP1 Tam Kapanış (1:${esc(m.tpR)} R)</span>
        </div>
      </div>

      <div class="bg-dark-900 border border-gray-800 rounded p-4 shadow-xl space-y-2">
        <div class="flex flex-wrap items-center justify-between gap-2 text-xs">
          <span class="font-bold uppercase tracking-wider text-gray-300">2. Puanlama Modeli (Toplam ${esc(m.totalScore)} Puan)</span>
          <span class="text-gray-200 font-semibold font-num">Giriş için ≥ ${esc(m.minScore)} gerekir</span>
        </div>
        <div class="flex gap-1 h-7 rounded overflow-hidden text-[10px] sm:text-[11px] font-bold">
          <div class="flex items-center justify-center bg-amber-500 text-slate-950 px-1.5 sm:px-2 truncate" style="width:${esc(m.wSweep)}%" title="Sweep + CHoCH + FVG (+${esc(m.wSweep)})">Sweep+CHoCH (+${esc(m.wSweep)})</div>
          <div class="flex items-center justify-center bg-sky-400 text-slate-950 px-1.5 sm:px-2 truncate" style="width:${esc(m.wConfirm)}%" title="Teyit (+${esc(m.wConfirm)})">Teyit (+${esc(m.wConfirm)})</div>
          <div class="flex items-center justify-center bg-emerald-500 text-slate-950 px-1.5 sm:px-2 truncate" style="width:${esc(m.wRBand)}%" title="R Bandı (+${esc(m.wRBand)})">R Bandı (+${esc(m.wRBand)})</div>
          <div class="flex items-center justify-center border border-dashed border-gray-700 text-gray-400 font-num px-1" style="width:${Math.max(0, 100 - m.totalScore)}%">${esc(m.totalScore)}</div>
        </div>
        <p class="text-[11px] text-gray-400">
          Not: Kokpitteki <strong class="text-gray-300">EMA(10)</strong>, <strong class="text-gray-300">SMA(50)</strong>, <strong class="text-gray-300">RSI(14)</strong> ve <strong class="text-gray-300">HMM Rejim</strong> göstergeleri yalnızca bilgi amaçlıdır; al/sat kararını etkilemez.
        </p>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div class="bg-dark-900 border border-gray-800 rounded p-4 shadow-xl space-y-2.5">
          <h3 class="text-xs font-bold uppercase tracking-wider text-gray-200">3. Gösterge &amp; Risk Değerleri</h3>
          <div class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-xs">
            <span class="text-gray-400">Swing Penceresi (swing_k)</span><span class="text-right font-semibold text-gray-100 font-num">Sağ/sol ${esc(m.swingK)} mum (son ${esc(m.lookbackBars)} ${esc(m.tf)})</span>
            <span class="text-gray-400">Süpürme Ömrü / CHoCH</span><span class="text-right font-semibold text-gray-100 font-num">≤ ${esc(m.setupAgeH1)} saat / ≤ ${esc(m.chochWin)} mum içinde</span>
            <span class="text-gray-400">FVG Minimum Boşluk</span><span class="text-right font-semibold text-gray-100 font-num">≥ ${esc(m.fvgGapAtr)} × ATR(${esc(m.atrPeriod)})</span>
            <span class="text-gray-400">Yapısal SL &amp; R Bandı</span><span class="text-right font-semibold text-gray-100 font-num">Fitil ± ${esc(m.slBufAtr)} ATR (${esc(m.rMin)}–${esc(m.rMax)} ATR)</span>
            <span class="text-gray-400">Hedef (TP1) / Lot Riski</span><span class="text-right font-bold text-emerald-400 font-num">1:${esc(m.tpR)} R Tam Kapanış · %${esc(m.riskPct)} Risk</span>
            <span class="text-gray-400">Pozisyon Limiti</span><span class="text-right font-semibold text-gray-100 font-num">Max ${esc(m.maxPos)} açık (1 / sembol)</span>
          </div>
        </div>

        <div class="bg-dark-900 border border-gray-800 rounded p-4 shadow-xl space-y-2.5">
          <h3 class="text-xs font-bold uppercase tracking-wider text-gray-200">4. İşlem Kesen Kalkanlar</h3>
          <div class="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-xs">
            <span class="text-gray-400">Fiyat Kayması / Bayatlık</span><span class="text-right font-semibold text-amber-400 font-num">&gt; ${esc(m.driftAtr)} ATR / &gt; ${esc(m.barGraceMin)} dk gecikme</span>
            <span class="text-gray-400">Bölge &amp; Bekleme</span><span class="text-right font-semibold text-gray-100 font-num">Bölge başı 1 · ${esc(m.cooldownMin)} dk cooldown</span>
            <span class="text-gray-400">HIGH Haber Kalkanı</span><span class="text-right font-semibold text-rose-400 font-num">${esc(m.newsBefore)} dk önce – ${esc(m.newsAfter)} dk sonra</span>
            <span class="text-gray-400">Rollover (Her Gün)</span><span class="text-right font-semibold text-rose-400 font-num">${esc(m.rolloverLabel)}</span>
            <span class="text-gray-400">Takvim / Açılış</span><span class="text-right font-semibold text-gray-100">${esc(calText)}</span>
            <span class="text-gray-400">Günlük Devre Kesici</span><span class="text-right font-semibold text-rose-400 font-num">-%${esc(m.ddLimitPct)} Zarar (${esc(m.dayBoundary)} sıfırlar)</span>
          </div>
        </div>
      </div>

      <div class="bg-dark-900 border border-gray-800 rounded p-4 shadow-xl space-y-2.5">
        <h3 class="text-xs font-bold uppercase tracking-wider text-gray-200">5. Emir Açılış Akışı (18 sn döngü · 2 sn SL/TP yönetimi)</h3>
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2 text-xs">
          <div class="p-2.5 rounded bg-dark-950 border border-gray-800"><div class="font-bold text-gray-100">1. Kapanmış ${esc(m.tf)}</div><div class="text-[11px] text-gray-400 mt-0.5">Son ${esc(m.minBars)}+ mum &amp; ATR(${esc(m.atrPeriod)})</div></div>
          <div class="p-2.5 rounded bg-dark-950 border border-gray-800"><div class="font-bold text-gray-100">2. Sweep+CHoCH</div><div class="text-[11px] text-gray-400 mt-0.5">FVG dahil ${esc(m.totalScore)} puan?</div></div>
          <div class="p-2.5 rounded bg-dark-950 border border-gray-800"><div class="font-bold text-gray-100">3. Kalkanlar</div><div class="text-[11px] text-gray-400 mt-0.5">Haber, takvim, bölge, drift</div></div>
          <div class="p-2.5 rounded bg-dark-950 border border-gray-800"><div class="font-bold text-gray-100">4. Risk Kilidi</div><div class="text-[11px] text-gray-400 mt-0.5">%${esc(m.ddLimitPct)} günlük DD, max ${esc(m.maxPos)}</div></div>
          <div class="p-2.5 rounded bg-dark-950 border border-emerald-800/70"><div class="font-bold text-emerald-400">5. Canlı Emir</div><div class="text-[11px] text-gray-400 mt-0.5">Mid fiyat, %${esc(m.riskPct)} lot, ${esc(m.tpR)}R TP</div></div>
        </div>
      </div>
    `;
    renderSvgChart();
  }

  function setStrategyGuideMode(mode) {
    currentMode = mode === 'bear' ? 'bear' : 'bull';
    renderSvgChart();
  }

  function switchStrategySubtab(subtab) {
    const target = subtab === 'guide' ? 'guide' : 'summary';
    window.activeStrategySubtab = target;
    if (window.AppRouter) window.AppRouter.update({ sub: target });

    const sumPane = document.getElementById('strat-subtab-summary');
    const guidePane = document.getElementById('strat-subtab-guide');
    const btnSum = document.getElementById('strat-subtab-btn-summary');
    const btnGuide = document.getElementById('strat-subtab-btn-guide');

    if (sumPane) sumPane.classList.toggle('hidden', target !== 'summary');
    if (guidePane) guidePane.classList.toggle('hidden', target !== 'guide');

    if (btnSum) {
      btnSum.className = target === 'summary'
        ? 'px-3 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition'
        : 'px-3 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    }
    if (btnGuide) {
      btnGuide.className = target === 'guide'
        ? 'px-3 py-1.5 rounded text-xs font-bold bg-blue-600 text-white transition'
        : 'px-3 py-1.5 rounded text-xs font-semibold text-gray-400 hover:text-white transition';
    }

    if (target === 'guide') {
      renderStrategyGuide(lastPipelineData);
    }
  }

  window.switchStrategySubtab = switchStrategySubtab;
  window.renderStrategyGuide = renderStrategyGuide;
  window.setStrategyGuideMode = setStrategyGuideMode;
})();
