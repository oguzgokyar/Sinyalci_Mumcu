"""Task 3 TDD: Kesin zamanlı işlem-olay ilişkilendirme testleri."""
from datetime import datetime, timedelta, timezone


def _mk_event(eid: str, ts_dt: datetime, *, ccy: str = "USD", impact: str = "HIGH", name: str = "NFP", prec: str = "EXACT"):
    from src.backtest.event_context.models import NormalizedEvent

    return NormalizedEvent(
        event_id=eid,
        provider_event_id=eid,
        dataset_version="v1",
        provider="tradingview",
        source_url="",
        event_name=name,
        currency=ccy,
        country="US",
        impact_raw="1",
        impact_normalized=impact,
        scheduled_at_utc=ts_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        scheduled_ts=int(ts_dt.timestamp()),
        released_at_utc=None,
        time_precision=prec,
        timing_basis="PROVIDER_OFFSET",
        raw_date_text=ts_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        retrieved_at_utc="2026-12-05T00:00:00Z",
    )


def _complete_cov():
    return {"status": "COMPLETE", "reason": "OK", "dataset_version": "v1"}


def test_news_window_exact_boundaries():
    from src.backtest.event_context.attribution import attribute_trade

    ev_t = datetime(2024, 3, 8, 13, 30, 0, tzinfo=timezone.utc)
    ev = _mk_event("e1", ev_t)

    # Tam -15dk sınırı (dahil)
    t_pre = {
        "id": 1, "symbol": "EURUSD", "direction": "BUY", "status": "CLOSED",
        "entry_time": (ev_t - timedelta(minutes=15)).isoformat(),
        "exit_time": (ev_t + timedelta(hours=2)).isoformat(),
    }
    res_pre = attribute_trade(t_pre, events=[ev], coverage_entry=_complete_cov(), coverage_exit=_complete_cov(), coverage_hold=_complete_cov())
    assert res_pre["entry_in_news_window"] is True
    assert res_pre["entry_phase"] == "PRE"
    assert res_pre["entry_delta_minutes"] == -15.0

    # Tam +15dk sınırı (dahil)
    t_post = {
        "id": 2, "symbol": "EURUSD", "direction": "BUY", "status": "CLOSED",
        "entry_time": (ev_t + timedelta(minutes=15)).isoformat(),
        "exit_time": (ev_t + timedelta(hours=2)).isoformat(),
    }
    res_post = attribute_trade(t_post, events=[ev], coverage_entry=_complete_cov(), coverage_exit=_complete_cov(), coverage_hold=_complete_cov())
    assert res_post["entry_in_news_window"] is True
    assert res_post["entry_phase"] == "POST"
    assert res_post["entry_delta_minutes"] == 15.0


def test_news_window_one_second_outside():
    from src.backtest.event_context.attribution import attribute_trade

    ev_t = datetime(2024, 3, 8, 13, 30, 0, tzinfo=timezone.utc)
    ev = _mk_event("e1", ev_t)

    t_before = {
        "id": 1, "symbol": "EURUSD", "direction": "BUY", "status": "CLOSED",
        "entry_time": (ev_t - timedelta(minutes=15, seconds=1)).isoformat(),
        "exit_time": (ev_t - timedelta(minutes=15, seconds=1) + timedelta(seconds=1)).isoformat(),
    }
    # Çıkış da pencere dışı olsun: entry = -15:01, exit = -15:01 -> daha açık: ikisi de -16dk..-15:01
    t_before["entry_time"] = (ev_t - timedelta(minutes=20)).isoformat()
    t_before["exit_time"] = (ev_t - timedelta(minutes=15, seconds=1)).isoformat()
    res = attribute_trade(t_before, events=[ev], coverage_entry=_complete_cov(), coverage_exit=_complete_cov(), coverage_hold=_complete_cov())
    assert res["entry_in_news_window"] is False
    assert res["exit_recorded_in_news_window"] is False
    assert res["held_through_news_window"] is False

    # Sağ sınırın 1 saniye dışı (+15dk 1sn)
    t_after = {
        "id": 2, "symbol": "EURUSD", "direction": "BUY", "status": "CLOSED",
        "entry_time": (ev_t + timedelta(minutes=15, seconds=1)).isoformat(),
        "exit_time": (ev_t + timedelta(minutes=40)).isoformat(),
    }
    res2 = attribute_trade(t_after, events=[ev], coverage_entry=_complete_cov(), coverage_exit=_complete_cov(), coverage_hold=_complete_cov())
    assert res2["entry_in_news_window"] is False
    assert res2["held_through_news_window"] is False


def test_event_instant_classified_as_event():
    from src.backtest.event_context.attribution import attribute_trade

    ev_t = datetime(2024, 3, 8, 13, 30, 0, tzinfo=timezone.utc)
    ev = _mk_event("e1", ev_t)
    tr = {
        "id": 3, "symbol": "EURUSD", "direction": "SELL", "status": "CLOSED",
        "entry_time": ev_t.isoformat(),
        "exit_time": (ev_t + timedelta(hours=1)).isoformat(),
    }
    res = attribute_trade(tr, events=[ev], coverage_entry=_complete_cov(), coverage_exit=_complete_cov(), coverage_hold=_complete_cov())
    assert res["entry_in_news_window"] is True
    assert res["entry_phase"] == "EVENT"
    assert res["entry_delta_minutes"] == 0.0


def test_preopened_trade_not_marked_entry_in_news():
    from src.backtest.event_context.attribution import attribute_trade

    # Saat 10:00'da sakin piyasada açıldı, 16:30'da NFP oldu, 16:31'de SL oldu
    ev_t = datetime(2024, 3, 8, 16, 30, 0, tzinfo=timezone.utc)
    ev = _mk_event("nfp", ev_t)
    tr = {
        "id": 4, "symbol": "EURUSD", "direction": "BUY", "status": "CLOSED",
        "entry_time": datetime(2024, 3, 8, 10, 0, 0, tzinfo=timezone.utc).isoformat(),
        "exit_time": datetime(2024, 3, 8, 16, 31, 0, tzinfo=timezone.utc).isoformat(),
    }
    res = attribute_trade(tr, events=[ev], coverage_entry=_complete_cov(), coverage_exit=_complete_cov(), coverage_hold=_complete_cov())
    assert res["entry_in_news_window"] is False
    assert res["held_through_news_window"] is True
    assert res["event_during_hold"] is True
    assert res["exit_recorded_in_news_window"] is True


def test_same_time_multiple_events_preserved():
    from src.backtest.event_context.attribution import attribute_trade

    ev_t = datetime(2024, 3, 8, 13, 30, 0, tzinfo=timezone.utc)
    e1 = _mk_event("nfp-1", ev_t, name="Non Farm Payrolls")
    e2 = _mk_event("unemp-2", ev_t, name="Unemployment Rate")
    tr = {
        "id": 5, "symbol": "EURUSD", "direction": "BUY", "status": "CLOSED",
        "entry_time": (ev_t - timedelta(minutes=5)).isoformat(),
        "exit_time": (ev_t + timedelta(hours=1)).isoformat(),
    }
    res = attribute_trade(tr, events=[e1, e2], coverage_entry=_complete_cov(), coverage_exit=_complete_cov(), coverage_hold=_complete_cov())
    assert res["entry_event_ids"] == ["nfp-1", "unemp-2"]
    assert res["exposure_seconds"] == 1200  # [-5dk .. +15dk] = 20dk (çift sayılmaz!)


def test_overlapping_windows_union_duration():
    from src.backtest.event_context.attribution import attribute_trade

    # 13:30 ve 13:45 iki olay: [13:15..13:45] U [13:30..14:00] = [13:15..14:00] = 45 dk (2700 sn), 60 dk değil!
    t1 = datetime(2024, 3, 8, 13, 30, 0, tzinfo=timezone.utc)
    t2 = datetime(2024, 3, 8, 13, 45, 0, tzinfo=timezone.utc)
    e1 = _mk_event("e1", t1)
    e2 = _mk_event("e2", t2)
    tr = {
        "id": 6, "symbol": "NAS100", "direction": "BUY", "status": "CLOSED",
        "entry_time": datetime(2024, 3, 8, 11, 0, 0, tzinfo=timezone.utc).isoformat(),
        "exit_time": datetime(2024, 3, 8, 16, 0, 0, tzinfo=timezone.utc).isoformat(),
    }
    res = attribute_trade(tr, events=[e1, e2], coverage_entry=_complete_cov(), coverage_exit=_complete_cov(), coverage_hold=_complete_cov())
    assert res["exposure_seconds"] == 2700


def test_missing_coverage_returns_unknown_not_false():
    from src.backtest.event_context.attribution import attribute_trade

    tr = {
        "id": 7, "symbol": "EURUSD", "direction": "BUY", "status": "CLOSED",
        "entry_time": "2024-03-08T10:00:00Z",
        "exit_time": "2024-03-08T12:00:00Z",
    }
    unk = {"status": "UNKNOWN", "reason": "NO_DATASET", "dataset_version": None}
    res = attribute_trade(tr, events=[], coverage_entry=unk, coverage_exit=unk, coverage_hold=unk)
    assert res["entry_in_news_window"] is None
    assert res["entry_news_state"] == "UNKNOWN"
    assert res["exit_recorded_in_news_window"] is None
    assert res["exit_news_state"] == "UNKNOWN"
    assert res["held_through_news_window"] is None
    assert res["hold_news_state"] == "UNKNOWN"


def test_m1_exit_touch_possible_boundary():
    from src.backtest.event_context.attribution import attribute_trade

    ev_t = datetime(2024, 3, 8, 13, 30, 0, tzinfo=timezone.utc)
    ev = _mk_event("e1", ev_t)
    # exit_time = 13:15:30 → M1 bar [13:14:30, 13:15:30], haber penceresi 13:15:00'da başlıyor
    # Dolayısıyla temas M1 içinde 13:14:40 (pencere dışı) ya da 13:15:10 (pencere içi) olabilir
    # Aynı şekilde exit_time = 13:15:00 (sınır) veya 13:45:30 → [13:44:30, 13:45:30] sınırı kesiyor → POSSIBLE
    tr = {
        "id": 8, "symbol": "EURUSD", "direction": "BUY", "status": "CLOSED",
        "entry_time": "2024-03-08T10:00:00Z",
        "exit_time": (ev_t + timedelta(minutes=15, seconds=20)).isoformat(),
    }
    res = attribute_trade(tr, events=[ev], coverage_entry=_complete_cov(), coverage_exit=_complete_cov(), coverage_hold=_complete_cov())
    assert res["exit_recorded_in_news_window"] is False
    assert res["exit_touch_overlap"] == "POSSIBLE"


def test_weekend_gap_and_hold_tagged():
    from src.backtest.event_context.attribution import attribute_trade

    # Cuma 16:00 NY (2024-03-08 21:00 UTC) açıldı → Pazar 19:00 NY (2024-03-10 23:00 UTC) kapandı
    tr = {
        "id": 9, "symbol": "EURUSD", "direction": "BUY", "status": "CLOSED",
        "entry_time": "2024-03-08T21:00:00Z",
        "exit_time": "2024-03-10T23:00:00Z",
    }
    res = attribute_trade(tr, events=[], coverage_entry=_complete_cov(), coverage_exit=_complete_cov(), coverage_hold=_complete_cov())
    assert res["held_over_weekend"] is True


def test_open_trade_censored_at_run_end():
    from src.backtest.event_context.attribution import attribute_trade

    # OPEN işlem: run_end = 2024-03-08T13:00:00Z; haber ise 13:30Z'de → run_end'den SONRA olduğu için dahil edilmez!
    ev_after = _mk_event("e-after", datetime(2024, 3, 8, 13, 30, 0, tzinfo=timezone.utc))
    tr = {
        "id": 10, "symbol": "EURUSD", "direction": "BUY", "status": "OPEN",
        "entry_time": "2024-03-08T10:00:00Z",
        "exit_time": None,
    }
    res = attribute_trade(
        tr,
        events=[ev_after],
        run_end_dt=datetime(2024, 3, 8, 13, 0, 0, tzinfo=timezone.utc),
        coverage_entry=_complete_cov(),
        coverage_exit=_complete_cov(),
        coverage_hold=_complete_cov(),
    )
    assert res["effective_end_utc"] == "2024-03-08T13:00:00Z"
    assert res["held_through_news_window"] is False
    assert res["exit_touch_overlap"] == "OPEN"
