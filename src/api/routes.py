from fastapi import APIRouter
from src.common.config import load_app_config
from src.storage.db_manager import DatabaseManager


router = APIRouter(prefix="/api/v1")
config = load_app_config()
db = DatabaseManager(
    sqlite_path=config.storage.sqlite_path,
    duckdb_path=config.storage.duckdb_path
)

is_bot_paused = False


@router.get("/health")
def get_health():
    return {
        "status": "ok",
        "app": "Sinyalci_Mumcu",
        "env": config.env,
        "is_paused": is_bot_paused
    }


@router.get("/strategy")
def get_strategy():
    return {
        "app": config.app_name,
        "risk": config.risk.model_dump(),
        "guards": config.guards.model_dump(),
        "instruments": {
            sym: inst.model_dump()
            for sym, inst in config.instruments.items()
        }
    }


@router.get("/positions")
def get_positions():
    open_trades = db.get_open_trades()
    return {
        "count": len(open_trades),
        "positions": open_trades
    }


@router.post("/control/pause")
def pause_bot():
    global is_bot_paused
    is_bot_paused = True
    return {"status": "ok", "is_paused": True, "message": "Bot execution paused"}


@router.post("/control/resume")
def resume_bot():
    global is_bot_paused
    is_bot_paused = False
    return {"status": "ok", "is_paused": False, "message": "Bot execution resumed"}


@router.post("/control/panic_close")
def panic_close():
    # In live mode this calls MT5 close all
    open_trades = db.get_open_trades()
    for t in open_trades:
        db.close_trade(trade_id=t["id"], exit_price=t["entry_price"], pnl=0.0, exit_reason="PANIC_CLOSE")
    return {
        "status": "ok",
        "action": "PANIC_CLOSE_TRIGGERED",
        "closed_count": len(open_trades)
    }
