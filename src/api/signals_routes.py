"""Sinyaller sayfası API rotaları (/api/v1/signals-view) — mevcut rotalardan izole."""
from fastapi import APIRouter, HTTPException, Query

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
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if res is None:
        raise HTTPException(status_code=404, detail=f"Koşu #{run_id} bulunamadı.")
    return res


@signals_router.get("/bt/runs/{run_id}/trades/{trade_id}")
def get_bt_sweep_trade_detail(run_id: int, trade_id: int, tf: str = Query("H1")):
    """Tek işlemin M1 grafiği, geometrisi ve 5 maddelik doğruluk denetimi."""
    try:
        res = bt_svc.build_backtest_trade_detail(_bt_registry(), run_id, trade_id, tf=tf)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if res is None:
        raise HTTPException(status_code=404, detail=f"Koşu #{run_id} / İşlem #{trade_id} bulunamadı.")
    return res
