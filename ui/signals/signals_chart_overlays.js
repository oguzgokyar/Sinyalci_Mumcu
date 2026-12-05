// ui/signals/signals_chart_overlays.js — Lightweight Charts v4.2.1 ISeriesPrimitive kanvas çizicileri
(function () {
  function hexToRgba(hex, alpha) {
    const h = String(hex || '#60a5fa').replace('#', '');
    const full = h.length === 3 ? h.split('').map((c) => c + c).join('') : h;
    const n = parseInt(full, 16);
    const r = (n >> 16) & 255, g = (n >> 8) & 255, b = n & 255;
    return `rgba(${r},${g},${b},${alpha})`;
  }

  function resolveX(chart, t, fallbackEdge, candles) {
    if (!chart || t == null) return fallbackEdge;
    const ts = chart.timeScale();
    let x = ts.timeToCoordinate(t);
    if (x !== null) return x;
    if (candles && candles.length) {
      if (t <= candles[0].time) {
        const x0 = ts.timeToCoordinate(candles[0].time);
        return x0 !== null ? x0 : 0;
      }
      if (t >= candles[candles.length - 1].time) {
        const xn = ts.timeToCoordinate(candles[candles.length - 1].time);
        return xn !== null ? xn : fallbackEdge;
      }
    }
    return fallbackEdge;
  }

  class ZoneRectPrimitive {
    constructor(opts, candles) {
      this.opts = opts;
      this.candles = candles || [];
      this._ctxRef = null;
      this._box = null;
    }

    attached(param) { this._ctxRef = param; }
    detached() { this._ctxRef = null; }

    updateAllViews() {
      this._box = null;
      if (!this._ctxRef) return;
      const { chart, series } = this._ctxRef;
      const y1 = series.priceToCoordinate(this.opts.p1);
      const y2 = series.priceToCoordinate(this.opts.p2);
      if (y1 === null || y2 === null) return;
      const x1 = resolveX(chart, this.opts.t1, 0, this.candles);
      const x2 = resolveX(chart, this.opts.t2, null, this.candles);
      this._box = {
        x1,
        x2,
        top: Math.min(y1, y2),
        height: Math.max(2, Math.abs(y2 - y1)),
      };
    }

    paneViews() {
      const self = this;
      return [{
        renderer() {
          return {
            draw(target) {
              if (!self._box) return;
              target.useMediaCoordinateSpace(({ context, mediaSize }) => {
                const b = self._box;
                const rx2 = b.x2 !== null ? b.x2 : mediaSize.width;
                const leftRaw = Math.min(b.x1, rx2);
                const rightRaw = Math.max(b.x1, rx2);
                if (rightRaw < 0 || leftRaw > mediaSize.width) return;
                const left = Math.max(0, leftRaw);
                const width = Math.max(4, Math.min(mediaSize.width, rightRaw) - left);
                context.save();
                context.fillStyle = hexToRgba(self.opts.color, self.opts.alpha ?? 0.14);
                context.fillRect(left, b.top, width, b.height);
                if (self.opts.border) {
                  context.strokeStyle = hexToRgba(self.opts.color, self.opts.borderAlpha ?? 0.55);
                  context.lineWidth = 1;
                  if (self.opts.dash) context.setLineDash([4, 3]);
                  context.strokeRect(left, b.top, width, b.height);
                }
                if (self.opts.label && width > 40) {
                  context.font = 'bold 10px ui-monospace, monospace';
                  const tw = context.measureText(self.opts.label).width;
                  const lx = Math.max(left + 4, left + width - tw - 10);
                  const ly = b.height >= 16 ? (b.top + b.height / 2) : Math.max(10, b.top - 9);
                  context.fillStyle = 'rgba(15, 23, 42, 0.92)';
                  context.fillRect(lx - 4, ly - 7, tw + 8, 14);
                  context.strokeStyle = hexToRgba(self.opts.color, 0.55);
                  context.lineWidth = 1;
                  context.strokeRect(lx - 4, ly - 7, tw + 8, 14);
                  context.fillStyle = hexToRgba(self.opts.color, 0.98);
                  context.textBaseline = 'middle';
                  context.fillText(self.opts.label, lx, ly);
                }
                context.restore();
              });
            },
          };
        },
      }];
    }
  }

  class SegmentLinePrimitive {
    constructor(opts, candles) {
      this.opts = opts;
      this.candles = candles || [];
      this._ctxRef = null;
      this._seg = null;
    }

    attached(param) { this._ctxRef = param; }
    detached() { this._ctxRef = null; }

    updateAllViews() {
      this._seg = null;
      if (!this._ctxRef) return;
      const { chart, series } = this._ctxRef;
      const y = series.priceToCoordinate(this.opts.price);
      if (y === null) return;
      const x1 = resolveX(chart, this.opts.t1, 0, this.candles);
      const x2 = resolveX(chart, this.opts.t2, null, this.candles);
      this._seg = { x1, x2, y };
    }

    paneViews() {
      const self = this;
      return [{
        renderer() {
          return {
            draw(target) {
              if (!self._seg) return;
              target.useMediaCoordinateSpace(({ context, mediaSize }) => {
                const s = self._seg;
                const x2 = s.x2 !== null ? s.x2 : mediaSize.width;
                if (Math.max(s.x1, x2) < 0 || Math.min(s.x1, x2) > mediaSize.width) return;
                context.save();
                context.strokeStyle = self.opts.color || '#f59e0b';
                context.lineWidth = self.opts.width || 1.5;
                if (self.opts.dash) context.setLineDash(self.opts.dash);
                context.beginPath();
                context.moveTo(s.x1, s.y);
                context.lineTo(x2, s.y);
                context.stroke();
                if (self.opts.label) {
                  context.font = 'bold 10px ui-monospace, monospace';
                  const tw = context.measureText(self.opts.label).width;
                  const lx = Math.max(4, Math.min(s.x1, x2) + 4);
                  const ly = Math.max(14, s.y - 4);
                  context.fillStyle = 'rgba(15, 23, 42, 0.92)';
                  context.fillRect(lx - 4, ly - 12, tw + 8, 14);
                  context.strokeStyle = hexToRgba(self.opts.color || '#f59e0b', 0.45);
                  context.lineWidth = 1;
                  context.strokeRect(lx - 4, ly - 12, tw + 8, 14);
                  context.fillStyle = self.opts.color || '#f59e0b';
                  context.textBaseline = 'bottom';
                  context.fillText(self.opts.label, lx, ly);
                }
                context.restore();
              });
            },
          };
        },
      }];
    }
  }

  window.SignalsOverlays = { ZoneRectPrimitive, SegmentLinePrimitive };
})();
