# Canlı Kokpit 5. Metrik Kartı — Günlük Özet (Takvim Seçicili & Pariteye Özgü) Uygulama Planı

**Tarih:** 2026-12-01  
**Durum:** Onay Bekliyor (`başla` bekleniyor)  
**Kapsam:** Canlı Kokpit (`#tab-cockpit`) `<!-- Metric Cards -->` bölümüne 5. metrik kartı olarak **Günlük Özet** kartının eklenmesi; takvim seçici (`<input type="date">`) ve gün okları (`◀` / `▶`) ile günler arası geçiş ve seçili pariteye (`currentSymbol`) özgü günlük özetin tek gerçek kaynaktan beslenmesi.  
**Ön Koşul / Plan Bağlamı:** `git log --oneline -10` (`26b02d0` son commit) ve mevcut uncommitted çalışma (`audit_events` / Loglar sekmesi) koddan doğrulandı. Plan kodu `/opt/data/cache/scratch` altında izole çalıştırılıp doğrulandı (`plan code: 14 passed in scratch` — 4 yeni özet testi + 10 `test_daily_pnl.py`).

---

## 1. Mevcut Durum Analizi (Koddan Doğrulanmış)

1. **Kokpit Metrik Kartları (`ui/index.html`, anchor `<!-- Metric Cards -->`):**
   - `ui/index.html:141-191` içinde `grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3` ızgarasında **4 kart** bulunuyor:
     1. *Anlık Fiyat & Durum* (`#card-symbol`, `#live-price`, `#price-change`, `#fsm-badge`)
     2. *Karar Zinciri* (`#score-badge`, `#regime-badge`)
     3. *SMT Divergence (DXY)* (`#smt-badge`, `#smt-reason`)
     4. *Piyasa Kalkanları* (`#news-guard`, `#swap-guard`, `#calendar-guard`, `#next-rollover`)
   - Mevcut testler `id="score-badge"`, `id="regime-badge"`, `id="next-rollover"`, `id="calendar-guard"` ve alt sıradaki `#cockpit-radar-card`, `#cockpit-chain-card`, `#cockpit-poi-card`, `#cockpit-logs-card`, `#cockpit-positions-panel` öğelerini sabitliyor (`tests/test_ui_sidebar.py`, `tests/test_ui_strategy_page.py`, `tests/test_market_calendar_api.py`).

2. **Parite Seçimi ve Güncelleme Akışı (`ui/index.html`):**
   - İlk açılışta `startApp()` (`ui/index.html:3611-3651`) `currentWatchlist[0]` değerini `currentSymbol` yapar.
   - Kullanıcı sağ kenar çubuğundan parite seçtiğinde `goToCockpitSymbol(sym)` → `selectSymbol(sym)` (`ui/index.html:1696-1707`) çalışır ve `currentSymbol` güncellenir.

3. **Günlük Arşiv ve Eksik Noktalar (`src/execution/daily_ledger.py`, `src/storage/db_manager.py`, `src/api/routes.py`):**
   - `daily_pnl` tablosu (`src/storage/db_manager.py:120-149`) gün başına `realized_profit`, `realized_loss`, `realized_net`, `win_count`, `loss_count`, `trades_closed`, `trades_opened`, `by_symbol`, `by_exit_reason`, `breaker_triggered` alanlarını saklıyor.
   - `GET /api/v1/daily-stats` (`src/api/routes.py:165-168`) yalnızca `daily_pnl` satırlarını döndürüyor.
   - **Tespit edilen 4 boşluk:**
     1. `realized_for_window()` (`src/execution/daily_ledger.py:18-54`) `by_symbol` sözlüğünü **yalnızca kapanan işlemlerden** üretiyor. O gün o paritede işlem **açılmış**, **hâlâ açık** veya **sinyal üretilmiş** ama kapanmamışsa `by_symbol[sym]` boş/yok görünüyor.
     2. `signals` tablosundaki günlük sinyal sayıları (`EXECUTED`, `EXPIRED`, `ACTIVE`, `CANCELLED`) ne genel ne de parite bazlı günlük özette yer alıyor.
     3. `daily_pnl` içinde kaydı olmayan boş bir gün (ör. hafta sonu, işlemsiz gün veya henüz yazılmamış bir tarih) seçildiğinde `daily-stats` boş liste döner; kokpit kartının gün sınırını (`tsi`/`utc`/`broker`) bilerek sıfır/boş özet üretmesi gerekir.
     4. Canlı DB'de eski günler (`2026-11-24`, `2026-11-25`) `utc`, `2026-11-26` sonrası `tsi` sınırıyla kaydedilmiş (`daily_pnl.day_boundary`). Var olan arşiv satırının kendi `day_start_utc`/`day_end_utc` aralığını korumak, yoksa aktif `circuit_cfg.day_boundary` ile pencere hesaplamak gerekir.
     5. `NAS100` / `USTEC` / `US100` / `NDX` eş anlamlıları parite filtresinde tekilleştirilmelidir (`NAS100` ↔ `USTEC`).

---

## 2. Tasarım Kararları

| Konu | Seçenekler | Önerilen Varsayılan | Gerekçe |
|---|---|---|---|
| **1. Gün Sınırı (Takvim günü)** | (A) Aktif `circuit_cfg.day_boundary` (canlıda `tsi`, 21:00 UTC) / (B) Sabit UTC | **(A) `circuit_cfg.day_boundary` + arşivli satırın kendi `day_start_utc/end_utc` aralığı** | Kokpitteki rakamların İşlemler masası, devre kesici ve `daily_pnl` arşiviyle birebir tutarlı olması için. |
| **2. Veri Kaynağı / Endpoint** | (A) Yeni `GET /api/v1/daily-summary?day=YYYY-MM-DD&symbol=SYM` / (B) Mevcut `/daily-stats`'ı UI'da birleştirmek | **(A) Yeni `GET /api/v1/daily-summary`** | Tek HTTP isteğinde hem genel günü hem seçili parite özetini (`trades` + `signals` + canlı `open_positions` + `daily_pnl`) atomik ve tutarlı döner; `/daily-stats` geriye dönük uyumlu kalır. |
| **3. Parite Özeti Kapsamı** | (A) Yalnızca kapalı işlem PnL / (B) Kapalı PnL + açık pozisyon/yüzen PnL (bugünse) + açılan işlem + günlük sinyal sayıları + çıkış nedeni | **(B) Tam özet** | İşlem kapanmayan günlerde bile paritenin gün içi aktivitesini (açık işlem, üretilen/düşen sinyal, durum) gösterir. |
| **4. Grid Yerleşimi (`<!-- Metric Cards -->`)** | (A) `lg:grid-cols-5` / (B) `lg:grid-cols-3 xl:grid-cols-5` | **(B) `grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5`** | 1280px+ masaüstünde 5 kart tek satırda; 1024–1279px aralığında tarih seçici sıkışmadan 3+2 temiz kırılır; 390px mobilde taşma yapmaz. |
| **5. Seçili Günün Korunması** | (A) Her poll'da bugüne dön / (B) Kullanıcı geçmiş günü seçtiyse parite değiştirse de o günde kal; "Bugün" butonuyla dön | **(B) Seçili günü koru** | Kullanıcı geçmiş bir günü incelerken başka bir pariteye tıkladığında veya arka plan yenilemesinde tarih sıfırlanmaz. |

---

## 3. Uygulama Adımları ve Tam Kod

### Görev 1: `DatabaseManager` Gün Penceresi Sorguları (`src/storage/db_manager.py`)

**Hedef:** Seçilen `[start_iso, end_iso)` aralığında açılan işlemleri ve üretilen sinyalleri sembol detaylarıyla okumak.  
**Anchor:** `src/storage/db_manager.py` içinde `count_trades_opened_between` metodu (yaklaşık satır 278) ve `get_signal_lifecycle_stats` metodu sonrası.

```python
    def get_trades_opened_between(self, start_iso: str, end_iso: str) -> List[Dict[str, Any]]:
        """[start, end) aralığında açılmış tüm işlemler."""
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM trades WHERE entry_time >= ? AND entry_time < ? ORDER BY id",
                (start_iso, end_iso),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_signals_between(self, start_iso: str, end_iso: str) -> List[Dict[str, Any]]:
        """[start, end) aralığında oluşturulmuş tüm sinyaller."""
        with sqlite3.connect(self.sqlite_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM signals WHERE created_at >= ? AND created_at < ? ORDER BY id",
                (start_iso, end_iso),
            ).fetchall()
            return [dict(r) for r in rows]
```

### Görev 2: Günlük & Pariteye Özgü Özet Hesaplayıcı (`src/execution/daily_ledger.py`)

**Hedef:** `YYYY-MM-DD` tarih etiketinden UTC penceresi üretmek, arşiv + canlı açık pozisyon + sinyal + işlem verilerini birleştirip `overall` ve `symbol_summary` üretmek.  
**Not:** `daily_pnl` satırları yalnızca `realized_for_window` üzerinden mevcut davranışını korur; yeni fonksiyonlar salt-okunur özet döner (`update()` yan etkisini değiştirmez, geçmiş gün sorgularken canlı DB'ye satır yazmaz).

```python
_SYM_ALIASES = {"USTEC": "NAS100", "US100": "NAS100", "NDX": "NAS100"}


def normalize_summary_symbol(symbol: Optional[str]) -> str:
    s = (symbol or "EURUSD").strip().upper()
    return _SYM_ALIASES.get(s, s)


def day_window_utc(day_str: str, boundary: str = "utc") -> tuple[datetime, datetime]:
    """YYYY-MM-DD gün etiketini boundary kuralına göre [start_utc, end_utc) aralığına çevirir."""
    from datetime import date
    from src.execution.autopilot_engine import DAY_START_HOUR_UTC

    d = date.fromisoformat(day_str)
    hour = DAY_START_HOUR_UTC.get(boundary, 0)
    shift = timedelta(hours=(24 - hour) % 24)
    start_utc = datetime(d.year, d.month, d.day, 0, 0, tzinfo=timezone.utc) - shift
    return start_utc, start_utc + timedelta(days=1)


def _symbol_status_label(sym_data: Dict[str, Any], is_today: bool) -> str:
    if sym_data["open_positions_count"] > 0 and is_today:
        return "Açık İşlemde"
    if sym_data["trades_closed"] > 0:
        if sym_data["realized_net"] > 0:
            return "Kârlı Gün"
        if sym_data["realized_net"] < 0:
            return "Zararlı Gün"
        return "Başa Baş"
    if sym_data["trades_opened"] > 0:
        return "İşlem Açıldı"
    if sym_data["signals_total"] > 0:
        return "Sinyal Var · İşlem Yok"
    return "İşlem Yok"


def build_daily_summary(
    engine: "AutopilotEngine",
    day: Optional[str] = None,
    symbol: Optional[str] = None,
) -> Dict[str, Any]:
    """Seçilen gün ve parite için genel + pariteye özgü günlük özet (salt okunur)."""
    from datetime import date
    from src.execution.autopilot_engine import compute_day_start, day_label

    boundary = engine.circuit_cfg.day_boundary
    now_dt = engine.clock.now().astimezone(timezone.utc)
    today_str = day_label(compute_day_start(now_dt, boundary), boundary)
    target_day = day or today_str
    target_date = date.fromisoformat(target_day)
    today_date = date.fromisoformat(today_str)

    archived = engine.db.get_daily_row(target_day)
    if archived and archived.get("day_start_utc") and archived.get("day_end_utc"):
        win_start = datetime.fromisoformat(archived["day_start_utc"])
        win_end = datetime.fromisoformat(archived["day_end_utc"])
        effective_boundary = archived.get("day_boundary") or boundary
    else:
        win_start, win_end = day_window_utc(target_day, boundary)
        effective_boundary = boundary

    is_today = target_day == today_str
    start_iso = win_start.isoformat()
    end_iso = win_end.isoformat()

    closed_trades = engine.db.get_closed_trades_between(start_iso, end_iso)
    opened_trades = engine.db.get_trades_opened_between(start_iso, end_iso)
    day_signals = engine.db.get_signals_between(start_iso, end_iso)

    profit = loss = 0.0
    wins = losses = zeros = 0
    by_symbol_map: Dict[str, Dict[str, Any]] = {}

    def _ensure_sym(raw_sym: str) -> Dict[str, Any]:
        ns = normalize_summary_symbol(raw_sym)
        return by_symbol_map.setdefault(
            ns,
            {
                "symbol": ns,
                "realized_profit": 0.0,
                "realized_loss": 0.0,
                "realized_net": 0.0,
                "trades_closed": 0,
                "trades_opened": 0,
                "win_count": 0,
                "loss_count": 0,
                "open_positions_count": 0,
                "unrealized_pnl": 0.0,
                "signals_total": 0,
                "signals_executed": 0,
                "signals_expired": 0,
                "signals_active": 0,
                "signals_cancelled": 0,
                "by_exit_reason": {},
                "last_exit_reason": None,
                "last_trade_pnl": None,
            },
        )

    for t in closed_trades:
        p = float(t.get("pnl") or 0.0)
        entry = _ensure_sym(t["symbol"])
        entry["trades_closed"] += 1
        entry["realized_net"] = round(entry["realized_net"] + p, 2)
        if p > 0:
            profit += p
            wins += 1
            entry["win_count"] += 1
            entry["realized_profit"] = round(entry["realized_profit"] + p, 2)
        elif p < 0:
            loss += p
            losses += 1
            entry["loss_count"] += 1
            entry["realized_loss"] = round(entry["realized_loss"] + p, 2)
        else:
            zeros += 1
        reason = t.get("exit_reason") or "UNKNOWN"
        er = entry["by_exit_reason"].setdefault(reason, {"n": 0, "pnl": 0.0})
        er["n"] += 1
        er["pnl"] = round(er["pnl"] + p, 2)
        entry["last_exit_reason"] = reason
        entry["last_trade_pnl"] = round(p, 2)

    for t in opened_trades:
        _ensure_sym(t["symbol"])["trades_opened"] += 1

    sig_counts = {"total": 0, "executed": 0, "expired": 0, "active": 0, "cancelled": 0}
    for s in day_signals:
        entry = _ensure_sym(s["symbol"])
        st = (s.get("status") or "").upper()
        sig_counts["total"] += 1
        entry["signals_total"] += 1
        if st == "EXECUTED":
            sig_counts["executed"] += 1
            entry["signals_executed"] += 1
        elif st == "EXPIRED":
            sig_counts["expired"] += 1
            entry["signals_expired"] += 1
        elif st == "ACTIVE":
            sig_counts["active"] += 1
            entry["signals_active"] += 1
        elif st == "CANCELLED":
            sig_counts["cancelled"] += 1
            entry["signals_cancelled"] += 1

    unrealized_total = 0.0
    open_count_total = 0
    breaker_active_now = False
    if is_today:
        live_positions = engine.get_live_positions()
        open_count_total = len(live_positions)
        for pos in live_positions:
            unrealized_total += float(pos.pnl or 0.0)
            entry = _ensure_sym(pos.symbol)
            entry["open_positions_count"] += 1
            entry["unrealized_pnl"] = round(entry["unrealized_pnl"] + float(pos.pnl or 0.0), 2)
        summary_state = engine.get_operations_summary()
        breaker_active_now = bool(summary_state.daily_circuit_breaker_active)
    elif archived:
        unrealized_total = float(archived.get("unrealized_at_close") or 0.0)
        open_count_total = int(archived.get("open_positions_at_close") or 0)

    realized_net = round(profit + loss, 2)
    unrealized_total = round(unrealized_total, 2)
    net_with_unrealized = round(realized_net + (unrealized_total if is_today else 0.0), 2)
    win_rate = round((wins / len(closed_trades) * 100.0), 1) if closed_trades else 0.0

    req_sym = normalize_summary_symbol(symbol)
    sym_summary = dict(_ensure_sym(req_sym))
    sym_closed = sym_summary["trades_closed"]
    sym_summary["win_rate_pct"] = (
        round((sym_summary["win_count"] / sym_closed * 100.0), 1) if sym_closed > 0 else 0.0
    )
    sym_summary["status_label"] = _symbol_status_label(sym_summary, is_today)

    prev_day = (target_date - timedelta(days=1)).isoformat()
    next_day = (target_date + timedelta(days=1)).isoformat() if target_date < today_date else None

    return {
        "day": target_day,
        "today": today_str,
        "is_today": is_today,
        "prev_day": prev_day,
        "next_day": next_day,
        "can_go_next": next_day is not None,
        "day_boundary": effective_boundary,
        "day_start_utc": start_iso,
        "day_end_utc": end_iso,
        "finalized": bool(archived and archived.get("finalized")),
        "overall": {
            "realized_profit": round(profit, 2),
            "realized_loss": round(loss, 2),
            "realized_net": realized_net,
            "unrealized_pnl": unrealized_total,
            "net_with_unrealized": net_with_unrealized,
            "win_count": wins,
            "loss_count": losses,
            "zero_count": zeros,
            "trades_closed": len(closed_trades),
            "trades_opened": len(opened_trades),
            "win_rate_pct": win_rate,
            "open_positions_count": open_count_total,
            "signals_total": sig_counts["total"],
            "signals_executed": sig_counts["executed"],
            "signals_expired": sig_counts["expired"],
            "signals_active": sig_counts["active"],
            "signals_cancelled": sig_counts["cancelled"],
            "breaker_triggered": bool((archived and archived.get("breaker_triggered")) or breaker_active_now),
            "breaker_triggered_at": archived.get("breaker_triggered_at") if archived else None,
            "circuit_active_now": breaker_active_now,
        },
        "symbol_summary": sym_summary,
        "by_symbol": {
            k: {
                "realized_net": v["realized_net"],
                "trades_closed": v["trades_closed"],
                "trades_opened": v["trades_opened"],
                "open_positions_count": v["open_positions_count"],
                "signals_total": v["signals_total"],
            }
            for k, v in sorted(by_symbol_map.items())
        },
    }
```

### Görev 3: API Uç Noktası (`src/api/routes.py`)

**Anchor:** `@router.get("/daily-stats/today")` hemen altı (`src/api/routes.py:175`).

```python
@router.get("/daily-summary")
def get_daily_summary(
    day: Optional[str] = Query(None, description="YYYY-MM-DD"),
    symbol: Optional[str] = Query(None, description="Seçili parite (ör. EURUSD)"),
):
    """Seçilen gün ve parite için genel + pariteye özgü günlük özet."""
    from datetime import date as _date
    from fastapi import HTTPException
    from src.execution.daily_ledger import build_daily_summary

    if day is not None:
        try:
            _date.fromisoformat(day)
        except ValueError:
            raise HTTPException(status_code=422, detail="Geçersiz tarih formatı (YYYY-MM-DD bekleniyor).")
    target_sym = symbol or live_engine.primary_symbol
    return build_daily_summary(autopilot_engine, day=day, symbol=target_sym)
```

### Görev 4: Canlı Kokpit 5. Metrik Kartı (`ui/index.html`)

**Anchor 1 (HTML):** `<!-- Metric Cards -->` konteyner satırı ve sonundaki kapanış `</div>` öncesi:
- `grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3` → `grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-3`
- 4. kart (`<!-- News & Swap Guards Card -->`) sonrasına `#cockpit-daily-summary-card` eklenir:
  - Üst şerit: `GÜNLÜK ÖZET` başlığı + `#ck-daily-status-badge` rozeti + sağda takvim navigasyonu:
    - `<button id="ck-daily-prev-btn" type="button" onclick="shiftCockpitDailySummary(-1)" ...>◀</button>`
    - `<input id="ck-daily-date-picker" type="date" onchange="onCockpitDailyDateChange(this.value)" style="color-scheme: dark;" ... />`
    - `<button id="ck-daily-next-btn" type="button" onclick="shiftCockpitDailySummary(1)" ...>▶</button>`
    - `<button id="ck-daily-today-btn" type="button" onclick="resetCockpitDailyToToday()" class="hidden ...">Bugün</button>`
  - Genel günlük özet satırı:
    - Net kâr/zarar: `<span id="ck-daily-overall-net">$0.00</span>` + `<span id="ck-daily-overall-meta">0 işlem · 0K/0Z</span>`
  - Pariteye özgü özet kutusu (`#ck-daily-symbol-box`):
    - Üst satır: `<span id="ck-daily-symbol">EURUSD</span>` + `<span id="ck-daily-sym-net">$0.00</span>`
    - Alt satır: `<div id="ck-daily-sym-trades">0 kapandı · 0 açık</div>` + `<div id="ck-daily-sym-signals">0 sinyal</div>`
    - Dip not: `<div id="ck-daily-sym-note">İşlem yok</div>`

**Anchor 2 (JS Entegrasyonu):**
- State: `let selectedDailySummaryDay = null;` (`cachedSummaryData` tanımının hemen altına).
- Fonksiyonlar:
  - `loadCockpitDailySummary(dayOverride = undefined)`: `/api/v1/daily-summary?symbol=${encodeURIComponent(currentSymbol)}${dayParam}` çağrısı yapar; `date-picker.max = d.today`, `date-picker.value = d.day`, `prev/next` durumları (`nextBtn.disabled = !d.can_go_next`), `todayBtn` görünürlüğü (`d.is_today ? hidden : visible`), genel net + meta ve seçili parite özetini (`#ck-daily-sym-*`) günceller.
  - `shiftCockpitDailySummary(deltaDays)`: mevcut `ck-daily-date-picker` tarihine `deltaDays` ekler, `today` sınırını aşmaz ve `loadCockpitDailySummary(nextStr)` çağırır.
  - `onCockpitDailyDateChange(val)`: geçerli `YYYY-MM-DD` seçildiğinde `selectedDailySummaryDay = val` yapıp `loadCockpitDailySummary(val)` çağırır.
  - `resetCockpitDailyToToday()`: `selectedDailySummaryDay = null` yapıp `loadCockpitDailySummary(null)` çağırır.
- Tetikleyiciler:
  - `selectSymbol(sym)` içinde `loadCockpitDailySummary()` çağrılır (mevcut `selectedDailySummaryDay` korunur!).
  - `startApp()` içinde ilk yüklemede `loadCockpitDailySummary()` çağrılır ve 15 sn'lik interval yalnızca `activeTab === 'cockpit'` ve bugünün günü seçiliyken (`!selectedDailySummaryDay || selectedDailySummaryDay === today`) kartı tazeler.
  - WebSocket `signals_tick` olayında bugün görüntüleniyorsa `loadCockpitDailySummary()` tetiklenir.

---

## 4. TDD Test Planı

Yeni test dosyası: `tests/test_daily_summary_cockpit.py`
1. `test_daily_summary_endpoint_aggregates_overall_and_symbol`: Kapanmış işlemler (`XAUUSD` + `EURUSD`), açılmış işlemler ve sinyaller (`EXECUTED`, `EXPIRED`) için `/api/v1/daily-summary?day=...&symbol=XAUUSD` yanıtının hem `overall` hem `symbol_summary` değerlerini doğru döndürdüğünü doğrular.
2. `test_daily_summary_includes_signals_and_open_positions_without_closed_trades`: O gün kapanan işlemi olmayan ama sinyali ve (bugün için) açık pozisyonu bulunan paritede `symbol_summary` içinde `open_positions_count`, `unrealized_pnl`, `signals_total` ve `status_label == "Açık İşlemde"` döndüğünü doğrular.
3. `test_daily_summary_empty_day_and_navigation_bounds`: İşlemsiz geçmiş günde hata yerine `trades_closed=0`, `prev_day`, `next_day`, `can_go_next=True`; bugünde ise `next_day=None`, `can_go_next=False` döndüğünü ve geçersiz tarih için `422` döndüğünü doğrular.
4. `test_daily_summary_normalizes_nas100_ustec_alias`: `NAS100` ve `USTEC` sorgularının aynı sembol özetini birleştirdiğini doğrular.
5. `test_cockpit_metric_cards_has_fifth_daily_summary_card_and_bindings`: `ui/index.html` içinde `<!-- Metric Cards -->` bloğunda 5. kart (`#cockpit-daily-summary-card`), takvim seçici (`#ck-daily-date-picker`), ok butonları (`#ck-daily-prev-btn`, `#ck-daily-next-btn`), parite özet alanları (`#ck-daily-symbol`, `#ck-daily-sym-net`, `#ck-daily-sym-trades`, `#ck-daily-sym-signals`) ve `selectSymbol`/`startApp` JS çağrılarını doğrular.

---

## 5. Uygulama Sırası, Doğrulama ve Dağıtım

1. **Testleri Yaz (RED):** `tests/test_daily_summary_cockpit.py` oluştur → `.venv/bin/pytest tests/test_daily_summary_cockpit.py` çalıştır ve fail ettiğini doğrula.
2. **Backend (GREEN):** `src/storage/db_manager.py` + `src/execution/daily_ledger.py` + `src/api/routes.py` değişikliklerini uygula → backend testlerini geç.
3. **Frontend (GREEN):** `ui/index.html` içinde 5. kartı ve JS bağlamalarını ekle → `<div` / `</div>` eşliğini ve tüm UI testlerini (`test_ui_sidebar.py`, `test_ui_strategy_page.py`, `test_ui_strategy_accordion.py`, `test_ui_audit_panel.py`, `test_market_calendar_api.py`, `test_daily_summary_cockpit.py`) geç.
4. **Tam Paket Testi:** `PYTHONPATH=. .venv/bin/pytest tests/ --ignore=tests/backtest -q` (hedef: mevcut `404` + yeni `5` = `409 passed`).
5. **Canlı Doğrulama (Uvicorn & Headless Chromium):**
   - `ps aux | grep [u]vicorn` ile PID al, reload et (`run_server.sh` ~3 sn içinde ayağa kaldırır).
   - `curl -s http://127.0.0.1:8000/api/v1/daily-summary` ve geçmiş gün (`?day=2026-11-30&symbol=XAUUSD`) doğrulaması.
   - `/opt/data/bin/chromium --headless=new` ile masaüstü (1440px) ve mobil (390px) DOM/taşma kontrolü (`scrollWidth <= clientWidth`).
6. **Obsidian Vault Senkronizasyonu:**
   - `vault/04_Gelisme_ve_Hafiza/Kokpit_Gunluk_Ozet_Karti_2026-12-01.md` oluştur.
   - `vault/00_Index.md` ve `vault/04_Gelisme_ve_Hafiza/Uygulama_Fazi_ve_Test_Raporu.md` güncelle.

---

## 6. Kabul Kriterleri

- [ ] `<!-- Metric Cards -->` bölümünde 5. kart olarak Günlük Özet kartı görünür, diğer 4 kartın tüm işlevleri ve ID'leri korunur.
- [ ] Takvim seçici (`<input type="date">`) ve `◀` / `▶` oklarıyla günler arasında geçiş yapılabilir; bugünün ilerisine geçilemez.
- [ ] Gün değiştiğinde genel günlük durum + seçili pariteye özgü özet güncellenir; parite değiştiğinde seçili gün korunarak o paritenin özeti gösterilir.
- [ ] Geçmiş gün, boş gün ve bugünkü canlı açık pozisyon durumları hatasız ve doğru TSİ/broker gün sınırıyla gösterilir.
- [ ] Tüm yeni ve mevcut testler yeşil döner; masaüstü ve 390px mobilde yatay taşma olmaz.
