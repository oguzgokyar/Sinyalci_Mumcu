"""Sinyaller sayfası API rotaları (/api/v1/signals-view) — mevcut rotalardan izole."""
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from src.execution import backtest_context_service as ctx_svc
from src.execution import backtest_view_service as bt_svc
from src.execution import signals_view_service as svc

signals_router = APIRouter(prefix="/api/v1/signals-view", tags=["signals-view"])


@signals_router.get("/feed")
def get_signals_feed(
    filter_mode: str = Query("meaningful", pattern="^(meaningful|smc|all)$"),
    symbol: str = Query("ALL"),
    limit: int = Query(120, ge=1, le=300),
):
    from src.api.routes import autopilot_engine, db

    return svc.build_signals_feed(
        db, autopilot_engine, filter_mode=filter_mode, symbol=symbol, limit=limit
    )


@signals_router.get("/signal/{signal_id}")
def get_signal_chart_detail(signal_id: int, tf: str = Query("H1")):
    from src.api.routes import autopilot_engine, db, live_engine

    try:
        res = svc.build_signal_chart_detail(db, autopilot_engine, live_engine, signal_id, tf=tf)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if res is None:
        raise HTTPException(status_code=404, detail=f"Sinyal #{signal_id} bulunamadı.")
    return res


@signals_router.get("/trade/{trade_id}")
def get_trade_chart_detail(trade_id: int, tf: str = Query("H1")):
    from src.api.routes import autopilot_engine, db, live_engine

    try:
        res = svc.build_trade_chart_detail(db, autopilot_engine, live_engine, trade_id, tf=tf)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if res is None:
        raise HTTPException(status_code=404, detail=f"İşlem #{trade_id} bulunamadı.")
    return res


@signals_router.get("/live/{symbol}")
def get_live_symbol_chart_detail(symbol: str, tf: str = Query("H1")):
    from src.api.routes import autopilot_engine, db, live_engine

    try:
        return svc.build_live_symbol_chart_detail(db, autopilot_engine, live_engine, symbol, tf=tf)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


def _bt_registry():
    """Backtest kayıt defterini istek başına açar (DuckDB bağlantısı paylaşılmaz)."""
    from src.backtest.registry import Registry

    return Registry()


@signals_router.get("/bt/runs")
def get_bt_sweep_runs():
    """B1 + B2: Sadece Sweep+CHoCH koşuları, kilitli dönem rozetiyle."""
    return bt_svc.list_sweep_backtest_runs(_bt_registry())


@signals_router.get("/bt/runs/{run_id}/trades")
def get_bt_sweep_run_trades(
    run_id: int,
    outcome: str = Query("all", pattern="^(all|win|loss|open)$"),
    symbol: str = Query("ALL"),
    sort_by: str = Query("newest", pattern="^(newest|oldest|best_r|worst_r)$"),
    offset: int = Query(0, ge=0),
    limit: int = Query(80, ge=1, le=200),
    context_filter: Optional[str] = Query(None),
    include_low_news: bool = Query(False),
):
    """B3: Yalnızca gerçekleşen işlemler; engellenen adaylar döndürülmez."""
    try:
        res = bt_svc.get_backtest_run_trades(
            _bt_registry(),
            run_id,
            outcome=outcome,
            symbol=symbol,
            sort_by=sort_by,
            offset=offset,
            limit=limit,
            context_filter=context_filter,
            include_low_news=include_low_news,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if res is None:
        raise HTTPException(status_code=404, detail=f"Koşu #{run_id} bulunamadı.")
    return res


@signals_router.get("/bt/runs/{run_id}/trades/{trade_id}")
def get_bt_sweep_trade_detail(
    run_id: int,
    trade_id: int,
    tf: str = Query("H1"),
    include_context: bool = Query(False),
    include_low_news: bool = Query(False),
):
    """Tek işlemin M1 grafiği, geometrisi ve 5 maddelik doğruluk denetimi."""
    try:
        res = bt_svc.build_backtest_trade_detail(
            _bt_registry(),
            run_id,
            trade_id,
            tf=tf,
            include_context=include_context,
            include_low_news=include_low_news,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if res is None:
        raise HTTPException(status_code=404, detail=f"Koşu #{run_id} / İşlem #{trade_id} bulunamadı.")
    return res


@signals_router.get("/bt/runs/{run_id}/trades/{trade_id}/context")
def get_bt_trade_market_context(
    run_id: int,
    trade_id: int,
    start: Optional[int] = Query(None),
    end: Optional[int] = Query(None),
    tf: str = Query("H1"),
    include_low_news: bool = Query(False),
):
    """Sınırlı pencere için haber (±15 dk) ve seans bağlamı (Sinyaller BT & Lab replay ortak)."""
    try:
        res = ctx_svc.build_context_for_trade_id(
            _bt_registry(),
            run_id,
            trade_id,
            start_ts=start,
            end_ts=end,
            tf=tf,
            include_low_news=include_low_news,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if res is None:
        raise HTTPException(status_code=404, detail=f"Koşu #{run_id} / İşlem #{trade_id} bulunamadı.")
    return res


@signals_router.get("/bt/runs/{run_id}/context-summary")
def get_bt_run_context_summary(
    run_id: int,
    symbol: str = Query("ALL"),
    outcome: str = Query("all", pattern="^(all|win|loss|open)$"),
    include_low_news: bool = Query(False),
):
    """Koşunun hazır yan dosyasından tüm işlemler için haber/seans özet tablosu."""
    res = ctx_svc.get_run_context_summary(
        _bt_registry(),
        run_id,
        symbol=symbol,
        outcome=outcome,
        include_low_news=include_low_news,
    )
    if res is None:
        raise HTTPException(status_code=404, detail=f"Koşu #{run_id} bulunamadı.")
    return res


@signals_router.post("/bt/runs/{run_id}/context-summary/analyze")
def analyze_bt_run_context(
    run_id: int,
    include_low_news: bool = Query(False),
    sync: bool = Query(False),
):
    """Kullanıcı isteğiyle tekil toplu bağlam analizi başlatır (otomatik çalışmaz)."""
    try:
        return ctx_svc.start_bulk_context_job(
            run_id,
            include_low_news=include_low_news,
            sync=sync,
            registry=_bt_registry() if sync else None,
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))


@signals_router.get("/bt/context/coverage")
def get_bt_context_coverage():
    """Aktif tarihsel takvim veri seti ve aylık × para birimi kapsam tablosu."""
    from src.backtest.event_context.coverage import coverage_summary

    return coverage_summary()
