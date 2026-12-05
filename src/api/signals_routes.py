"""Sinyaller sayfası API rotaları (/api/v1/signals-view) — mevcut rotalardan izole."""
from fastapi import APIRouter, HTTPException, Query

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
