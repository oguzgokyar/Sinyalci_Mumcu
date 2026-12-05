// ui/signals/signals_event_context.js — Backtest haber ±15dk, kapalı seans & boşluk denetim katmanı
(function () {
  const TSI_OFFSET_SEC = 10800; // Sabit UTC+3 (Europe/Istanbul); istemci tarayıcı DST farkından bağımsız

  function pad2(n) {
    return String(Math.floor(Math.abs(n))).padStart(2, '0');
  }

  function fmtUtcAndTsi(tsSec) {
    if (tsSec == null || Number.isNaN(Number(tsSec))) return { utc: '--', tsi: '--' };
    const u = new Date(Number(tsSec) * 1000);
    const t = new Date((Number(tsSec) + TSI_OFFSET_SEC) * 1000);
    const fmt = (d) => `${pad2(d.getUTCDate())}.${pad2(d.getUTCMonth() + 1)}.${d.getUTCFullYear()} ${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}`;
    return {
      utc: `${fmt(u)} UTC`,
      tsi: `${fmt(t)} TSİ`,
    };
  }

  function rawTsOf(c) {
    if (!c) return null;
    return c.rawTime != null ? Number(c.rawTime) : Number(c.time);
  }

  function estimateBarWidth(tsScale, candles, idx, tfSec) {
    const xi = tsScale.timeToCoordinate(candles[idx].time);
    if (xi === null) return 8;
    if (idx + 1 < candles.length && (rawTsOf(candles[idx + 1]) - rawTsOf(candles[idx])) === tfSec) {
      const xn = tsScale.timeToCoordinate(candles[idx + 1].time);
      if (xn !== null && xn > xi) return xn - xi;
    }
    if (idx - 1 >= 0 && (rawTsOf(candles[idx]) - rawTsOf(candles[idx - 1])) === tfSec) {
      const xp = tsScale.timeToCoordinate(candles[idx - 1].time);
      if (xp !== null && xi > xp) return xi - xp;
    }
    return 8;
  }

  /**
   * UTC saniyesini mum içinde doğrusal oransal X koordinatına çevirir.
   * Hafta sonu/veri boşluğu üzerinden ASLA interpolasyon yapmaz; boşluktaysa seam orta noktası döner.
   * Görünüm dışındaysa null döner (kenara fallback yok).
   */
  function resolveUtcX(chart, candles, tUtc, tfSec) {
    if (!chart || !candles || !candles.length || tUtc == null) return null;
    const step = Number(tfSec || 3600);
    const firstTs = rawTsOf(candles[0]);
    const lastTs = rawTsOf(candles[candles.length - 1]);
    if (tUtc < firstTs || tUtc >= lastTs + step) return null;

    const tsScale = chart.timeScale();
    let lo = 0;
    let hi = candles.length - 1;
    let idx = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      const mt = rawTsOf(candles[mid]);
      if (mt <= tUtc) {
        idx = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    if (idx < 0) return null;

    const cLeft = candles[idx];
    const leftTs = rawTsOf(cLeft);
    const xLeft = tsScale.timeToCoordinate(cLeft.time);
    if (xLeft === null) return null;

    // Mum hücresi içindeyse (bar-içi oran; Lightweight Charts bar koordinatı hücre merkezindedir)
    if (tUtc < leftTs + step) {
      const barW = estimateBarWidth(tsScale, candles, idx, step);
      const frac = (tUtc - leftTs) / step;
      return { x: xLeft + (frac - 0.5) * barW, inGap: false };
    }

    // İki mum arasındaki takvim boşluğu (hafta sonu / CME arası): doğrusal interpolasyon YOK, seam ortası
    if (idx + 1 < candles.length) {
      const xRight = tsScale.timeToCoordinate(candles[idx + 1].time);
      if (xRight !== null) {
        return { x: (xLeft + xRight) / 2, inGap: true, xLeft, xRight };
      }
    }
    return null;
  }

  class TimeWindowPrimitive {
    constructor(opts, candles, tfSec) {
      this.opts = opts || {};
      this.candles = candles || [];
      this.tfSec = Number(tfSec || 3600);
      this._ctxRef = null;
      this._geom = null;
    }

    attached(param) { this._ctxRef = param; }
    detached() { this._ctxRef = null; this._geom = null; }

    updateAllViews() {
      this._geom = null;
      if (!this._ctxRef || !this._ctxRef.chart) return;
      const chart = this._ctxRef.chart;
      const rStart = resolveUtcX(chart, this.candles, this.opts.startTs, this.tfSec);
      const rEnd = resolveUtcX(chart, this.candles, this.opts.endTs, this.tfSec);
      const rEv = this.opts.eventTs != null ? resolveUtcX(chart, this.candles, this.opts.eventTs, this.tfSec) : null;
      if (!rStart && !rEnd && !rEv) return;
      this._geom = { rStart, rEnd, rEv };
    }

    paneViews() {
      const self = this;
      return [{
        zOrder() { return 'bottom'; },
        renderer() {
          return {
            draw(target) {
              if (!self._geom) return;
              target.useMediaCoordinateSpace(({ context, mediaSize }) => {
                const { rStart, rEnd, rEv } = self._geom;
                const h = mediaSize.height;
                const w = mediaSize.width;
                const color = self.opts.color || '#ef4444';
                const alpha = self.opts.alpha ?? 0.14;

                context.save();
                // Her iki uç da aynı kesintisiz bölgedeyse gerçek oransal bant çiz
                if (rStart && rEnd && !rStart.inGap && !rEnd.inGap) {
                  const left = Math.max(0, Math.min(rStart.x, rEnd.x));
                  const right = Math.min(w, Math.max(rStart.x, rEnd.x));
                  if (right >= 0 && left <= w && right > left) {
                    context.fillStyle = color;
                    context.globalAlpha = alpha;
                    context.fillRect(left, 0, right - left, h);
                    context.globalAlpha = 0.45;
                    context.strokeStyle = color;
                    context.lineWidth = 1;
                    context.strokeRect(left, 0, right - left, h);
                  }
                }

                // Merkez açıklama çizgisi (H4'te 30dk çok dar olsa da konumu net gösterir)
                const evX = rEv ? rEv.x : (rStart && rEnd ? (rStart.x + rEnd.x) / 2 : null);
                if (evX !== null && evX >= 0 && evX <= w) {
                  context.globalAlpha = self.opts.lineAlpha ?? 0.85;
                  context.strokeStyle = color;
                  context.lineWidth = 1;
                  context.setLineDash(self.opts.dash || [4, 3]);
                  context.beginPath();
                  context.moveTo(evX, 0);
                  context.lineTo(evX, h);
                  context.stroke();
                  context.setLineDash([]);

                  if (self.opts.label) {
                    context.font = 'bold 10px ui-monospace, monospace';
                    const txt = self.opts.label;
                    const tw = context.measureText(txt).width;
                    const bx = Math.max(4, Math.min(w - tw - 10, evX - tw / 2));
                    const by = self.opts.badgeY ?? 8;
                    context.globalAlpha = 0.92;
                    context.fillStyle = '#0f172a';
                    context.fillRect(bx - 4, by, tw + 8, 15);
                    context.strokeStyle = color;
                    context.lineWidth = 1;
                    context.strokeRect(bx - 4, by, tw + 8, 15);
                    context.fillStyle = color;
                    context.textBaseline = 'middle';
                    context.fillText(txt, bx, by + 7.5);
                  }
                }
                context.restore();
              });
            },
          };
        },
      }];
    }
  }

  class GapDividerPrimitive {
    constructor(opts, candles, tfSec) {
      this.opts = opts || {};
      this.candles = candles || [];
      this.tfSec = Number(tfSec || 3600);
      this._ctxRef = null;
      this._x = null;
    }

    attached(param) { this._ctxRef = param; }
    detached() { this._ctxRef = null; this._x = null; }

    updateAllViews() {
      this._x = null;
      if (!this._ctxRef || !this._ctxRef.chart) return;
      const midTs = Math.floor((Number(this.opts.startTs) + Number(this.opts.endTs)) / 2);
      const r = resolveUtcX(this._ctxRef.chart, this.candles, midTs, this.tfSec);
      if (r && r.inGap) this._x = r.x;
    }

    paneViews() {
      const self = this;
      return [{
        zOrder() { return 'bottom'; },
        renderer() {
          return {
            draw(target) {
              if (self._x === null) return;
              target.useMediaCoordinateSpace(({ context, mediaSize }) => {
                const x = self._x;
                if (x < -10 || x > mediaSize.width + 10) return;
                const color = self.opts.color || '#94a3b8';
                context.save();
                context.globalAlpha = 0.22;
                context.fillStyle = color;
                context.fillRect(x - 3, 0, 6, mediaSize.height);
                context.globalAlpha = 0.6;
                context.strokeStyle = color;
                context.setLineDash([2, 3]);
                context.beginPath();
                context.moveTo(x, 0);
                context.lineTo(x, mediaSize.height);
                context.stroke();
                context.setLineDash([]);
                if (self.opts.label) {
                  context.font = 'bold 9px ui-monospace, monospace';
                  const tw = context.measureText(self.opts.label).width;
                  const bx = Math.max(4, Math.min(mediaSize.width - tw - 10, x - tw / 2));
                  context.globalAlpha = 0.9;
                  context.fillStyle = '#0f172a';
                  context.fillRect(bx - 4, 26, tw + 8, 14);
                  context.strokeStyle = color;
                  context.strokeRect(bx - 4, 26, tw + 8, 14);
                  context.fillStyle = color;
                  context.textBaseline = 'middle';
                  context.fillText(self.opts.label, bx, 33);
                }
                context.restore();
              });
            },
          };
        },
      }];
    }
  }

  class ContextLayerGroupPrimitive {
    constructor(items, candles, tfSec) {
      this.items = items || [];
      this.candles = candles || [];
      this.tfSec = Number(tfSec || 3600);
      this._ctxRef = null;
      this._resolved = [];
    }

    attached(param) { this._ctxRef = param; }
    detached() { this._ctxRef = null; this._resolved = []; }

    updateAllViews() {
      this._resolved = [];
      if (!this._ctxRef || !this._ctxRef.chart) return;
      const chart = this._ctxRef.chart;
      for (const item of this.items) {
        if (item.kind === 'gap') {
          const midTs = Math.floor((Number(item.startTs) + Number(item.endTs)) / 2);
          const r = resolveUtcX(chart, this.candles, midTs, this.tfSec);
          if (r && r.inGap) this._resolved.push({ item, xGap: r.x });
        } else {
          const rStart = resolveUtcX(chart, this.candles, item.startTs, this.tfSec);
          const rEnd = resolveUtcX(chart, this.candles, item.endTs, this.tfSec);
          const rEv = item.eventTs != null ? resolveUtcX(chart, this.candles, item.eventTs, this.tfSec) : null;
          if (rStart || rEnd || rEv) this._resolved.push({ item, rStart, rEnd, rEv });
        }
      }
    }

    paneViews() {
      const self = this;
      return [{
        zOrder() { return 'bottom'; },
        renderer() {
          return {
            draw(target) {
              if (!self._resolved.length) return;
              target.useMediaCoordinateSpace(({ context, mediaSize }) => {
                const h = mediaSize.height;
                const w = mediaSize.width;
                const badges = [];

                context.save();
                // 1. Bantları, boşluk ayraçlarını ve dikey açıklama çizgilerini çiz
                for (const entry of self._resolved) {
                  const { item } = entry;
                  if (item.kind === 'gap') {
                    const x = entry.xGap;
                    if (x < -10 || x > w + 10) continue;
                    context.globalAlpha = 0.22;
                    context.fillStyle = item.color || '#94a3b8';
                    context.fillRect(x - 3, 0, 6, h);
                    context.globalAlpha = 0.6;
                    context.strokeStyle = item.color || '#94a3b8';
                    context.setLineDash([2, 3]);
                    context.beginPath();
                    context.moveTo(x, 0);
                    context.lineTo(x, h);
                    context.stroke();
                    context.setLineDash([]);
                    if (item.label) badges.push({ x, label: item.label, color: item.color || '#94a3b8', priority: 3 });
                    continue;
                  }

                  const { rStart, rEnd, rEv } = entry;
                  const color = item.color || '#ef4444';
                  if (rStart && rEnd && !rStart.inGap && !rEnd.inGap) {
                    const left = Math.max(0, Math.min(rStart.x, rEnd.x));
                    const right = Math.min(w, Math.max(rStart.x, rEnd.x));
                    if (right >= 0 && left <= w && right > left) {
                      context.fillStyle = color;
                      context.globalAlpha = item.alpha ?? 0.14;
                      context.fillRect(left, 0, right - left, h);
                      context.globalAlpha = 0.4;
                      context.strokeStyle = color;
                      context.lineWidth = 1;
                      context.strokeRect(left, 0, right - left, h);
                    }
                  }

                  const evX = rEv ? rEv.x : (rStart && rEnd ? (rStart.x + rEnd.x) / 2 : null);
                  if (evX !== null && evX >= 0 && evX <= w) {
                    context.globalAlpha = item.lineAlpha ?? 0.85;
                    context.strokeStyle = color;
                    context.lineWidth = 1;
                    context.setLineDash(item.dash || [4, 3]);
                    context.beginPath();
                    context.moveTo(evX, 0);
                    context.lineTo(evX, h);
                    context.stroke();
                    context.setLineDash([]);

                    if (item.label) {
                      badges.push({
                        x: evX,
                        label: item.label,
                        color,
                        priority: item.priority ?? 1,
                      });
                    }
                  }
                }

                // 2. Çakışmasız üst rozet yerleşimi (en fazla 3 kat; sığmazsa temiz nokta pini)
                badges.sort((a, b) => (b.priority - a.priority) || (a.x - b.x));
                const laneRights = [-Infinity, -Infinity, -Infinity];
                context.font = 'bold 10px ui-monospace, monospace';
                context.textBaseline = 'middle';

                for (const b of badges) {
                  const tw = context.measureText(b.label).width;
                  const bx = Math.max(4, Math.min(w - tw - 10, b.x - tw / 2));
                  const bRight = bx + tw + 8;
                  let placedLane = -1;
                  for (let l = 0; l < laneRights.length; l += 1) {
                    if (bx >= laneRights[l] + 6) {
                      placedLane = l;
                      laneRights[l] = bRight;
                      break;
                    }
                  }
                  if (placedLane >= 0) {
                    const by = 6 + placedLane * 17;
                    context.globalAlpha = 0.92;
                    context.fillStyle = '#0f172a';
                    context.fillRect(bx - 4, by, tw + 8, 15);
                    context.strokeStyle = b.color;
                    context.lineWidth = 1;
                    context.strokeRect(bx - 4, by, tw + 8, 15);
                    context.fillStyle = b.color;
                    context.fillText(b.label, bx, by + 7.5);
                  } else {
                    // Yer daraldığında çakışan yazı yerine temiz üst işaret pini çiz
                    context.globalAlpha = 0.95;
                    context.fillStyle = b.color;
                    context.beginPath();
                    context.arc(b.x, 8, 3, 0, Math.PI * 2);
                    context.fill();
                  }
                }
                context.restore();
              });
            },
          };
        },
      }];
    }
  }

  function buildPrimitives(candles, marketContext, tfSec, opts = {}) {
    if (!marketContext || !candles || !candles.length) return [];
    const items = [];

    if (opts.showSessions) {
      const seenGap = new Set();
      (marketContext.intervals || []).forEach((iv) => {
        if (iv.code === 'INSTRUMENT_CLOSED' && iv.has_candles === false) {
          const hrs = Math.max(1, Math.round((iv.end_ts - iv.start_ts) / 3600));
          const key = `${iv.start_ts}:${iv.end_ts}`;
          if (seenGap.has(key)) return;
          seenGap.add(key);
          const lbl = iv.detail.includes('Hafta sonu') ? `Hafta Sonu · ${hrs}s` : `${iv.detail} · ${hrs}s`;
          items.push({
            kind: 'gap',
            startTs: iv.start_ts,
            endTs: iv.end_ts,
            label: lbl,
            color: '#94a3b8',
          });
          return;
        }
        const palette = {
          INSTRUMENT_CLOSED: { color: '#94a3b8', alpha: 0.14, dash: [2, 2] },
          CASH_SESSION_CLOSED: { color: '#64748b', alpha: 0.08, dash: [4, 4] },
          BANK_HOLIDAY: { color: '#eab308', alpha: 0.11, dash: [3, 3] },
          ROLLOVER: { color: '#f59e0b', alpha: 0.15, dash: [2, 2] },
          RULE_BLOCK: { color: '#f97316', alpha: 0.12, dash: [5, 3] },
        }[iv.code];
        if (!palette) return;
        items.push({
          kind: 'window',
          startTs: iv.start_ts,
          endTs: iv.end_ts,
          color: palette.color,
          alpha: palette.alpha,
          dash: palette.dash,
          lineAlpha: 0.35,
        });
      });
    }

    if (opts.showNews) {
      const byTs = new Map();
      (marketContext.events || []).forEach((ev) => {
        const k = String(ev.event_ts);
        if (!byTs.has(k)) byTs.set(k, []);
        byTs.get(k).push(ev);
      });
      byTs.forEach((group) => {
        const high = group.find((e) => e.impact === 'HIGH') || group[0];
        const extra = group.length > 1 ? ` +${group.length - 1}` : '';
        const tsiShort = fmtUtcAndTsi(high.event_ts).tsi.slice(11, 16);
        const color = high.impact === 'HIGH' ? '#ef4444' : '#f97316';
        const isHit = group.some((e) => e.overlaps_entry || e.overlaps_exit);
        const priority = isHit ? 4 : (high.impact === 'HIGH' ? 2 : 1);
        items.push({
          kind: 'window',
          startTs: high.start_ts,
          endTs: high.end_ts,
          eventTs: high.event_ts,
          color,
          alpha: high.impact === 'HIGH' ? 0.18 : 0.11,
          dash: [4, 3],
          label: `${high.currency} ${high.title.slice(0, 12)}${extra} ${tsiShort}`,
          priority,
        });
      });
    }

    return items.length ? [new ContextLayerGroupPrimitive(items, candles, tfSec)] : [];
  }

  function pill(text, tone) {
    const cls = tone === 'danger'
      ? 'bg-red-950/80 text-red-300 border-red-800'
      : (tone === 'warn'
        ? 'bg-amber-950/80 text-amber-300 border-amber-800'
        : (tone === 'ok'
          ? 'bg-emerald-950/80 text-emerald-300 border-emerald-800'
          : 'bg-gray-900 text-gray-300 border-gray-700'));
    return `<span class="px-1.5 py-0.5 rounded border text-[10px] font-bold ${cls}">${text}</span>`;
  }

  function renderInspectorContext(detail) {
    const st = window.SignalsState;
    if (!detail || detail.kind !== 'bt_trade') return '';
    if (!st.layers.news && !st.layers.sessions) return '';
    const mc = detail.market_context;
    if (!mc) {
      return '<div id="sig-context-box" class="bg-dark-950 border border-gray-800 rounded p-2.5 text-[11px] text-gray-400">Haber / seans bağlamı yükleniyor…</div>';
    }
    const ex = mc.trade_exposure || {};
    const cov = mc.coverage || {};
    const esc = st.esc;

    const entryBadge = ex.entry_news_state === 'YES'
      ? pill(`Haberde Giriş (${ex.entry_delta_minutes > 0 ? '+' : ''}${ex.entry_delta_minutes} dk · ${ex.entry_phase})`, 'danger')
      : (ex.entry_news_state === 'NO' ? pill('Giriş Haber Dışı', 'ok') : pill('Giriş Kapsamı UNKNOWN', 'warn'));

    const holdBadge = ex.hold_news_state === 'YES'
      ? pill(`Haber Sırasında Açık (${Math.round((ex.exposure_seconds || 0) / 60)} dk)`, 'warn')
      : (ex.hold_news_state === 'NO' ? pill('Taşıma Temiz', 'ok') : pill('Taşıma Kapsamı UNKNOWN', 'warn'));

    const exitBadge = ex.exit_news_state === 'OPEN'
      ? pill('Dönem Sonu Açık', 'neutral')
      : (ex.exit_news_state === 'YES'
        ? pill('Çıkış Haber Penceresinde', 'danger')
        : (ex.exit_touch_overlap === 'POSSIBLE'
          ? pill('M1 Çıkış Sınır Teması (Olası)', 'warn')
          : (ex.exit_news_state === 'NO' ? pill('Çıkış Haber Dışı', 'ok') : pill('Çıkış UNKNOWN', 'warn'))));

    const sessPills = (ex.entry_session_tags || ['NORMAL']).map((tag) => {
      if (tag === 'NORMAL') return pill('Normal Seans', 'ok');
      if (tag === 'INSTRUMENT_CLOSED') return pill('Ürün Kapalı', 'danger');
      if (tag === 'CASH_SESSION_CLOSED') return pill('Nakit Seans Kapalı', 'neutral');
      if (tag === 'BANK_HOLIDAY') return pill('Banka Tatili', 'warn');
      if (tag === 'ROLLOVER') return pill('Rollover', 'warn');
      return pill(esc(tag), 'warn');
    }).join(' ');

    const weekendPill = ex.held_over_weekend ? pill('Hafta Sonu Taşındı', 'neutral') : '';

    const evRows = (mc.events || []).slice(0, 12).map((ev) => {
      const startFmt = fmtUtcAndTsi(ev.start_ts);
      const endFmt = fmtUtcAndTsi(ev.end_ts);
      const evFmt = fmtUtcAndTsi(ev.event_ts);
      const hitTag = ev.overlaps_entry ? 'Giriş' : (ev.overlaps_exit ? 'Çıkış' : (ev.overlaps_hold ? 'Açıkken' : 'Pencere'));
      return `
        <div class="flex items-center justify-between gap-2 py-1 border-t border-gray-800/70 text-[10px]">
          <div class="min-w-0">
            <span class="font-bold ${ev.impact === 'HIGH' ? 'text-red-300' : 'text-amber-300'}">${esc(ev.currency)} · ${esc(ev.impact)}</span>
            <span class="text-gray-200">${esc(ev.title)}</span>
            <div class="text-gray-500">${esc(evFmt.tsi)} (${esc(evFmt.utc)}) · Pencere: ${esc(startFmt.tsi.slice(11, 16))}–${esc(endFmt.tsi.slice(11, 16))}</div>
          </div>
          <span class="shrink-0 px-1.5 py-0.5 rounded bg-dark-900 border border-gray-700 text-gray-300">${hitTag}</span>
        </div>`;
    }).join('');

    const tfHint = (detail.timeframe === 'H1' || detail.timeframe === 'H4')
      ? '<div class="text-[10px] text-gray-500">Not: Çubuk içi oransal konum (fiyat yolu değil). ±15 dk hassas inceleme için M15 seçin.</div>'
      : '';

    const warnHtml = (mc.warnings || []).map((w) => `<div class="text-[10px] text-amber-300">⚠ ${esc(w)}</div>`).join('');

    return `
      <div id="sig-context-box" class="bg-dark-950 border border-gray-800 rounded p-2.5 space-y-2 text-[11px] font-num">
        <div class="flex flex-wrap items-center justify-between gap-1 border-b border-gray-800/80 pb-1">
          <span class="font-bold text-gray-200 uppercase text-[10px] tracking-wider">Haber ±15dk &amp; Seans Denetimi</span>
          <span class="text-[10px] text-gray-400">Kapsam: <b class="${cov.status === 'COMPLETE' ? 'text-emerald-400' : 'text-amber-300'}">${esc(cov.status || 'UNKNOWN')}</b> (${esc(mc.dataset_version || 'yok')})</span>
        </div>
        <div class="flex flex-wrap gap-1">${entryBadge} ${holdBadge} ${exitBadge} ${sessPills} ${weekendPill}</div>
        ${warnHtml}
        ${tfHint}
        ${evRows ? `<div class="max-h-36 overflow-y-auto">${evRows}</div>` : '<div class="text-[10px] text-gray-500">Bu grafik penceresinde (±15 dk) HIGH/MEDIUM ekonomik olay yok.</div>'}
      </div>`;
  }

  window.SignalsEventContext = {
    TSI_OFFSET_SEC,
    fmtUtcAndTsi,
    resolveUtcX,
    TimeWindowPrimitive,
    GapDividerPrimitive,
    ContextLayerGroupPrimitive,
    buildPrimitives,
    renderInspectorContext,
  };
})();
