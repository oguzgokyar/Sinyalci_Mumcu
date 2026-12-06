// ui/signals/signals_chart.js — Sinyaller grafik yöneticisi (Sweep+CHoCH, FVG, R:R, TP2, Ön Likidite + Canlı Akış)
(function () {
  const S = () => window.SignalsState;
  let chart = null;
  let candleSeries = null;
  let priceLines = [];
  let primitives = [];
  let lastBar = null;
  let renderedCandles = [];
  let activeDetail = null;
  let pendingDetail = null;
  let viewportKey = null;   // son konumlandırılan kayıt; aynı kayıtta (katman aç/kapa) kullanıcı zoom'u korunur

  // Kayıt kimliği: tür + koşu/işlem/sinyal + parite + zaman dilimi
  function detailViewportKey(d) {
    return JSON.stringify([
      d.kind || null, d.run_id ?? null,
      (d.trade && d.trade.id) ?? null,
      (d.signal && (d.signal.id ?? d.signal.signal_uid)) ?? null,
      d.symbol || null, d.timeframe || null,
    ]);
  }

  // Fiyat ekseni sürüklenince LWC rightPriceScale.autoScale=false kalıcı olur; tek grafik
  // nesnesi tüm kayıtlarda yeniden kullanıldığından yeni kayıtta otomatik ölçek geri açılır.
  // R3: seviyesi olan kayıtta görünür aralık kurulum odağına daraltılır; LWC otomatik ölçeği
  // yalnızca görünür mumlara uyduğundan SL–Giriş–TP bandı dikeyde de büyür. Mum gizlenmez.
  function resetViewport(detail) {
    try { chart.priceScale('right').applyOptions({ autoScale: true }); } catch (e) {}
    const range = detail ? focusRange(detail, renderedCandles) : null;
    if (range) chart.timeScale().setVisibleLogicalRange(range);
    else chart.timeScale().fitContent();
  }

  const FOCUS_MARGIN_BARS = 3;
  const FOCUS_OPEN_RIGHT_BARS = 2;
  const FOCUS_MIN_BARS = 24;
  const LEVEL_MARKER_MARGIN_PX = 20;

  function isoSec(iso) {
    if (!iso) return null;
    const ms = new Date(iso).getTime();
    return Number.isNaN(ms) ? null : Math.floor(ms / 1000);
  }

  // Zamanı içeren mumun indeksi (mum açılışı <= t olan son mum); saat dilimi kaymasından bağımsız.
  function barIndexAt(candles, sec) {
    let idx = 0;
    for (let i = 0; i < candles.length; i += 1) {
      const t = candles[i].rawTime ?? candles[i].time;
      if (t <= sec) idx = i; else break;
    }
    return idx;
  }

  // Kurulum odağı: yapı başlangıcı − 3 bar … çıkış + 3 bar (açık kayıtta son mum + 2), en az 24 bar.
  // Seviyesi olmayan kayıtta (canlı radar) veya Odak kapalıyken null → tüm pencere.
  function focusRange(detail, candles) {
    const st = S();
    if (!st.layers || st.layers.focus === false) return null;
    if (!detail || !detail.signal || !candles || !candles.length) return null;
    const lv = detail.levels || {};
    if (lv.entry == null || detail.kind === 'live_radar') return null;
    const tr = detail.trade || {};
    const sig = detail.signal || {};
    const s = detail.structure || {};
    const entrySec = isoSec(tr.entry_time || sig.created_at);
    const starts = [s.swept_swing_time, s.choch_ref_time, s.fvg_start_time, s.sweep_time]
      .map(isoSec).filter((x) => x !== null);
    if (entrySec !== null) starts.push(entrySec);
    if (!starts.length) return null;
    const last = candles.length - 1;
    let from = barIndexAt(candles, Math.min(...starts)) - FOCUS_MARGIN_BARS;
    const exitSec = isoSec(tr.exit_time || sig.closed_at);
    let to = exitSec !== null
      ? barIndexAt(candles, exitSec) + FOCUS_MARGIN_BARS
      : last + FOCUS_OPEN_RIGHT_BARS;
    if (to - from + 1 < FOCUS_MIN_BARS) from = to - FOCUS_MIN_BARS + 1;
    if (from < 0) {
      from = 0;
      to = Math.max(to, FOCUS_MIN_BARS - 1);
    }
    return { from, to };
  }

  // Odak düğmesi: aynı kayıtta görünümü anında yeniden konumlar (katman toggle'larından farklı olarak).
  function refocus() {
    if (!chart || !activeDetail || !renderedCandles.length) return;
    resetViewport(activeDetail);
  }

  function tfSeconds(tf) {
    if (tf === 'M15') return 900;
    if (tf === 'H4') return 14400;
    return 3600;
  }

  function tzOffsetSec() {
    return -(new Date().getTimezoneOffset() * 60);
  }

  function toChartTime(iso, tf, candles) {
    if (!iso) return null;
    const sec = Math.floor(new Date(iso).getTime() / 1000) + tzOffsetSec();
    const step = tfSeconds(tf);
    const snapped = Math.floor(sec / step) * step;
    if (!candles || !candles.length) return snapped;
    const hit = candles.find((c) => c.time === snapped);
    if (hit) return hit.time;
    // En yakın barı bul (ör. M15/H4 geçişinde H1 zamanı)
    let best = candles[0].time;
    let bestDiff = Math.abs(best - snapped);
    for (const c of candles) {
      const d = Math.abs(c.time - snapped);
      if (d < bestDiff) { best = c.time; bestDiff = d; }
    }
    return best;
  }

  function clearOverlays() {
    if (!candleSeries) return;
    priceLines.forEach((l) => { try { candleSeries.removePriceLine(l); } catch (e) {} });
    priceLines = [];
    primitives.forEach((p) => { try { candleSeries.detachPrimitive(p); } catch (e) {} });
    primitives = [];
    try { candleSeries.setMarkers([]); } catch (e) {}
  }

  function ensureChart(symbol) {
    const container = document.getElementById('sig-chart-container');
    if (!container || typeof LightweightCharts === 'undefined' || container.clientWidth <= 0) return null;

    const prec = S().decimalsFor(symbol);
    const minMove = Number(Math.pow(10, -prec).toFixed(prec));

    if (!chart) {
      container.innerHTML = '';
      chart = LightweightCharts.createChart(container, {
        width: container.clientWidth,
        height: 390,
        layout: { background: { color: '#06090e' }, textColor: '#9ca3af' },
        grid: { vertLines: { color: '#111723' }, horzLines: { color: '#111723' } },
        crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
        timeScale: { borderColor: '#1e293b', timeVisible: true, secondsVisible: false },
        rightPriceScale: { borderColor: '#1e293b', autoScale: true },
      });
      candleSeries = chart.addCandlestickSeries({
        upColor: '#0ecb81', downColor: '#f6465d',
        borderVisible: false, wickUpColor: '#0ecb81', wickDownColor: '#f6465d',
        priceFormat: { type: 'price', precision: prec, minMove },
        autoscaleInfoProvider: (original) => {
          const res = original();
          if (!res || !res.priceRange || !activeDetail) return res;
          const lv = activeDetail.levels || {};
          const ly = S().layers || {};
          const pts = [];
          if (activeDetail.signal && lv.entry != null) {
            if (lv.sl != null) pts.push(Number(lv.sl));
            if (ly.rr && lv.tp1 != null) pts.push(Number(lv.tp1));
            if (activeDetail.has_tp2 !== false && ly.tp2 && lv.tp2 != null) pts.push(Number(lv.tp2));
          }
          if (!pts.length) return res;
          let lo = res.priceRange.minValue;
          let hi = res.priceRange.maxValue;
          pts.forEach((p) => {
            if (!Number.isNaN(p)) { lo = Math.min(lo, p); hi = Math.max(hi, p); }
          });
          const pad = (hi - lo) * 0.04;
          // R3: odakta mumlar genişleyince LWC işaret (Sweep/Giriş okları) boşluğunu bar
          // genişliğiyle büyütür (≈48 px); bu SL–TP bandını ezer. Seviyeli kayıtta 20 px ile sınırla.
          const m = res.margins;
          const margins = m
            ? { above: Math.min(m.above, LEVEL_MARKER_MARGIN_PX), below: Math.min(m.below, LEVEL_MARKER_MARGIN_PX) }
            : m;
          return {
            ...res,
            priceRange: { minValue: lo - pad, maxValue: hi + pad },
            ...(margins ? { margins } : {}),
          };
        },
      });

    } else {
      clearOverlays();
      candleSeries.applyOptions({
        priceFormat: { type: 'price', precision: prec, minMove },
      });
      if (container.clientWidth > 0) chart.applyOptions({ width: container.clientWidth });
    }
    candleSeries.applyOptions({
      priceLineVisible: Boolean(activeDetail && activeDetail.is_live),
      lastValueVisible: Boolean(activeDetail && activeDetail.is_live),
    });
    return candleSeries;
  }

  function resize() {
    const container = document.getElementById('sig-chart-container');
    if (!container || container.clientWidth <= 0) return;
    if (pendingDetail) { renderDetail(pendingDetail); return; }
    if (chart) chart.applyOptions({ width: container.clientWidth });
  }


  function addLine(price, color, title, style = 0, width = 1) {
    if (price == null || Number.isNaN(Number(price))) return;
    priceLines.push(candleSeries.createPriceLine({
      price: Number(price),
      color,
      lineWidth: width,
      lineStyle: style,
      axisLabelVisible: true,
      title,
    }));
  }

  function addPrimitive(prim) {
    if (typeof candleSeries.attachPrimitive !== 'function') return;
    candleSeries.attachPrimitive(prim);
    primitives.push(prim);
  }

  function renderDetail(detail) {
    const noticeEl = document.getElementById('sig-chart-notice');
    if (!detail) return;
    activeDetail = detail;
    pendingDetail = detail;
    const series = ensureChart(detail.symbol);
    if (!series) return;
    pendingDetail = null;

    const offset = tzOffsetSec();
    const rawCandles = detail.candles || [];
    renderedCandles = rawCandles.map((c) => ({ ...c, rawTime: c.time, time: c.time + offset }));

    if (!detail.has_candles || renderedCandles.length === 0) {
      series.setData([]);
      lastBar = null;
      if (noticeEl) {
        noticeEl.innerText = detail.candle_notice || 'Bu kayıt için mum verisi bulunamadı.';
        noticeEl.classList.remove('hidden');
      }
      return;
    }

    if (noticeEl) noticeEl.classList.add('hidden');
    series.setData(renderedCandles);
    lastBar = { ...renderedCandles[renderedCandles.length - 1] };

    const layers = S().layers;
    const { ZoneRectPrimitive, SegmentLinePrimitive } = window.SignalsOverlays;
    const tf = detail.timeframe || 'H1';
    const lastTime = renderedCandles[renderedCandles.length - 1].time;
    const marks = [];
    const st = detail.structure;
    const rad = detail.radar;
    const lv = detail.levels || {};
    const sig = detail.signal;
    const tr = detail.trade;

    const endZoneTime = tr && tr.exit_time
      ? toChartTime(tr.exit_time, tf, renderedCandles)
      : lastTime;

    // 1. Yapı Katmanı (Sweep + CHoCH)
    if (layers.structure && st && st.strategy_core === 'sweep_reversal') {
      const tSwp0 = toChartTime(st.swept_swing_time, tf, renderedCandles);
      const tSwp1 = toChartTime(st.sweep_time, tf, renderedCandles);
      const tChc0 = toChartTime(st.choch_ref_time, tf, renderedCandles);
      const tChc1 = toChartTime(st.choch_time, tf, renderedCandles);
      const isBuy = st.direction === 'BUY';

      addPrimitive(new SegmentLinePrimitive({
        t1: tSwp0, t2: tSwp1, price: st.swept_level,
        color: '#f59e0b', dash: [4, 3], width: 1.5,
        label: isBuy ? 'SSL Sweep' : 'BSL Sweep',
      }, renderedCandles));

      addPrimitive(new SegmentLinePrimitive({
        t1: tChc0, t2: tChc1, price: st.choch_level,
        color: '#06b6d4', dash: [], width: 2,
        label: 'CHoCH',
      }, renderedCandles));

      if (tSwp1 !== null) {
        marks.push({
          time: tSwp1,
          position: isBuy ? 'belowBar' : 'aboveBar',
          color: '#f59e0b',
          shape: isBuy ? 'arrowUp' : 'arrowDown',
          text: 'Sweep',
        });
      }
    } else if (layers.structure && rad && rad.pending_sweep) {
      const ps = rad.pending_sweep;
      const t0 = toChartTime(ps.swept_swing_time, tf, renderedCandles);
      const t1 = toChartTime(ps.sweep_time, tf, renderedCandles);
      addPrimitive(new SegmentLinePrimitive({
        t1: t0, t2: t1, price: ps.swept_level, color: '#f59e0b', dash: [4, 3], width: 1.5, label: 'Taze Sweep',
      }, renderedCandles));
      if (ps.needed_choch_level != null && ps.needed_choch_ref_time) {
        addPrimitive(new SegmentLinePrimitive({
          t1: toChartTime(ps.needed_choch_ref_time, tf, renderedCandles),
          t2: lastTime,
          price: ps.needed_choch_level,
          color: '#06b6d4',
          dash: [3, 3],
          width: 1.5,
          label: 'Beklenen CHoCH',
        }, renderedCandles));
      }
    }

    // 2. Bacak FVG veya Legacy OB Bölgesi
    if (layers.fvg && st) {
      if (st.fvg_bottom != null && st.fvg_top != null) {
        addPrimitive(new ZoneRectPrimitive({
          t1: toChartTime(st.fvg_start_time, tf, renderedCandles),
          t2: endZoneTime,
          p1: st.fvg_bottom,
          p2: st.fvg_top,
          color: '#a855f7',
          alpha: 0.16,
          border: true,
          label: 'Bacak FVG',
        }, renderedCandles));
      } else if (st.ob_bottom != null && st.ob_top != null) {
        addPrimitive(new ZoneRectPrimitive({
          t1: renderedCandles[Math.max(0, renderedCandles.length - 40)].time,
          t2: endZoneTime,
          p1: st.ob_bottom,
          p2: st.ob_top,
          color: '#06b6d4',
          alpha: 0.14,
          border: true,
          label: 'Legacy OB',
        }, renderedCandles));
      }
    }

    // 3. Ön Likidite / Canlı BSL-SSL Havuzu
    if (layers.liquidity) {
      if (detail.barrier && sig) {
        const b = detail.barrier;
        addPrimitive(new SegmentLinePrimitive({
          t1: toChartTime(b.timestamp, tf, renderedCandles),
          t2: endZoneTime,
          price: b.price,
          color: '#9ca3af',
          dash: [5, 4],
          width: 1,
          label: `Ön ${b.kind}`,
        }, renderedCandles));
      } else if (rad && (rad.nearest_bsl || rad.nearest_ssl)) {
        if (rad.nearest_bsl) {
          addPrimitive(new SegmentLinePrimitive({
            t1: toChartTime(rad.nearest_bsl.timestamp, tf, renderedCandles),
            t2: lastTime,
            price: rad.nearest_bsl.price,
            color: '#10b981',
            dash: [4, 4],
            width: 1,
            label: 'BSL',
          }, renderedCandles));
        }
        if (rad.nearest_ssl) {
          addPrimitive(new SegmentLinePrimitive({
            t1: toChartTime(rad.nearest_ssl.timestamp, tf, renderedCandles),
            t2: lastTime,
            price: rad.nearest_ssl.price,
            color: '#ef4444',
            dash: [4, 4],
            width: 1,
            label: 'SSL',
          }, renderedCandles));
        }
      }
    }

    // 4. Giriş / SL / TP1 / TP2 + R:R Kutuları
    if (st && st.structural_sl != null && !sig) {
      addLine(st.structural_sl, '#f6465d', 'Yapısal SL', 2, 1);
    }
    if (sig && lv.entry != null) {
      const tEntry = toChartTime((tr && tr.entry_time) || sig.created_at, tf, renderedCandles);
      const isBuy = String(sig.direction || '').toUpperCase().includes('BUY');

      if (layers.rr) {
        if (lv.sl != null) {
          addPrimitive(new ZoneRectPrimitive({
            t1: tEntry, t2: endZoneTime, p1: lv.entry, p2: lv.sl,
            color: '#f6465d', alpha: 0.12, border: false,
          }, renderedCandles));
        }
        if (lv.tp1 != null) {
          addPrimitive(new ZoneRectPrimitive({
            t1: tEntry, t2: endZoneTime, p1: lv.entry, p2: lv.tp1,
            color: '#0ecb81', alpha: 0.11, border: false,
          }, renderedCandles));
        }
      }

      addLine(lv.entry, '#3b82f6', 'Giriş', 0, 2);
      addLine(lv.sl, '#f6465d', 'SL (-1R)', 2, 1);
      addLine(lv.tp1, '#0ecb81', 'TP1 (+2R)', 2, 1);
      if (detail.has_tp2 !== false && layers.tp2 && lv.tp2 != null) {
        addLine(lv.tp2, '#a855f7', 'TP2 (+4R)', 3, 1);
      }

      if (tEntry !== null) {
        marks.push({
          time: tEntry,
          position: isBuy ? 'belowBar' : 'aboveBar',
          color: '#3b82f6',
          shape: isBuy ? 'arrowUp' : 'arrowDown',
          text: tr ? 'Emir Girişi' : 'Sinyal',
        });
      }
      if (tr && tr.exit_time) {
        const tExit = toChartTime(tr.exit_time, tf, renderedCandles);
        if (tExit !== null) {
          marks.push({
            time: tExit,
            position: Number(tr.pnl || 0) >= 0 ? 'aboveBar' : 'belowBar',
            color: Number(tr.pnl || 0) >= 0 ? '#0ecb81' : '#f6465d',
            shape: 'circle',
            text: tr.exit_reason || 'Çıkış',
          });
        }
      }
    }

    marks.sort((a, b) => a.time - b.time);
    series.setMarkers(marks);

    // 5. Talep-Üzerine Haber ±15dk & Seans Denetim Katmanları (varsayılan kapalı; arka planda çizilir)
    if (detail.market_context && (layers.news || layers.sessions) && window.SignalsEventContext) {
      const ctxPrims = window.SignalsEventContext.buildPrimitives(
        renderedCandles,
        detail.market_context,
        tfSeconds(tf),
        { showNews: Boolean(layers.news), showSessions: Boolean(layers.sessions) }
      );
      ctxPrims.forEach((p) => addPrimitive(p));
    }

    const key = detailViewportKey(detail);
    if (key !== viewportKey) {
      viewportKey = key;
      resetViewport(detail);
    }
  }

  function onWsPrice(sym, price, updatedAt) {
    const detail = S().detail;
    if (!detail || !detail.is_live || !candleSeries || !lastBar) return;
    if (S().normalizeSym(sym) !== S().normalizeSym(detail.symbol)) return;
    const px = Number(price);
    if (!px || Number.isNaN(px)) return;

    const rawSec = updatedAt ? Math.floor(new Date(updatedAt).getTime() / 1000) : Math.floor(Date.now() / 1000);
    const step = tfSeconds(detail.timeframe || 'H1');
    const bucket = Math.floor((rawSec + tzOffsetSec()) / step) * step;
    if (bucket > lastBar.time) {
      lastBar = { time: bucket, open: px, high: px, low: px, close: px };
    } else {
      lastBar = {
        ...lastBar,
        high: Math.max(lastBar.high, px),
        low: Math.min(lastBar.low, px),
        close: px,
      };
    }
    candleSeries.update(lastBar);
  }

  const chartContainer = document.getElementById('sig-chart-container');
  if (chartContainer) window.ViewRuntime.observeWidth(chartContainer, resize);

  window.SignalsChart = { renderDetail, resize, onWsPrice, focusRange, refocus };
})();
