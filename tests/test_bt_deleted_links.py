def test_signals_cache_cannot_resurrect_deleted_run(monkeypatch):
    from src.execution import backtest_view_service as svc
    svc.clear_caches()
    stale={'id':56,'spec':{}}
    svc._RUN_TRADES_CACHE[56]=stale
    class Deleted:
        def get_run(self,rid,with_trades=True): return None
    assert svc._get_run_cached(Deleted(),56) is None


def test_signals_rejects_legacy_before_loading_trade_payload(monkeypatch):
    from src.execution import backtest_view_service as svc
    class Legacy:
        def get_run(self,rid,with_trades=True):
            assert not with_trades, 'metadata validation must precede payload loading'
            return {'id':rid,'spec':{'kv':{'chain_experiment_config':'{"strategy_core":"legacy"}'}}}
    svc.clear_caches()
    assert svc._get_run_cached(Legacy(),18) is None
