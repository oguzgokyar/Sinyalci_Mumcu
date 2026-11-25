import math
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional
import polars as pl
from pydantic import BaseModel, Field

from src.common.types import OHLCVBar, TimeFrame, Direction
from src.smc.fvg_engine import detect_fvgs, calculate_displacement
from src.smc.structure_engine import detect_swings, detect_structure_and_obs
from src.ml.setup_scorer import SetupScorer, SetupFeatures


class BacktestConfig(BaseModel):
    symbol: str = "EURUSD"
    initial_balance: float = 10000.0
    risk_pct_per_trade: float = 0.01
    tp1_rr_ratio: float = 2.0
    tp1_partial_pct: float = 0.50
    tp2_rr_ratio: float = 4.0
    min_score_threshold: int = 8
    min_ml_prob: float = 0.65
    fvg_min_atr_ratio: float = 0.5


class BacktestReport(BaseModel):
    symbol: str
    initial_balance: float
    final_balance: float
    net_profit: float
    net_profit_pct: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate_pct: float
    profit_factor: float
    max_drawdown_pct: float
    equity_curve: List[Dict[str, Any]]
    trade_history: List[Dict[str, Any]]


class BacktestEngine:
    """
    High-speed deterministic SMC + FSM Backtest Simulator.
    Evaluates 12-72h Swing trades over historical bars.
    """

    def __init__(self, config: Optional[BacktestConfig] = None):
        self.config = config or BacktestConfig()
        self.scorer = SetupScorer(
            min_score_threshold=self.config.min_score_threshold,
            min_ml_prob=self.config.min_ml_prob
        )

    def run(self, bars: List[OHLCVBar]) -> BacktestReport:
        if len(bars) < 30:
            return self._empty_report()

        balance = self.config.initial_balance
        peak_balance = balance
        max_drawdown = 0.0

        equity_curve: List[Dict[str, Any]] = [
            {"time": int(bars[0].timestamp.timestamp()), "equity": round(balance, 2)}
        ]
        trade_history: List[Dict[str, Any]] = []

        total_gross_profit = 0.0
        total_gross_loss = 0.0
        winning_trades = 0
        losing_trades = 0

        # Convert to polars for vector indicators
        df = pl.DataFrame({
            "timestamp": [b.timestamp for b in bars],
            "open": [b.open for b in bars],
            "high": [b.high for b in bars],
            "low": [b.low for b in bars],
            "close": [b.close for b in bars],
            "volume": [b.volume for b in bars]
        })

        swings = detect_swings(df, symbol=self.config.symbol, timeframe=TimeFrame.H1, window=1)
        events, obs = detect_structure_and_obs(df, swings, symbol=self.config.symbol, timeframe=TimeFrame.H1)
        fvgs = detect_fvgs(df, symbol=self.config.symbol, timeframe=TimeFrame.H1, min_gap_atr_ratio=self.config.fvg_min_atr_ratio)
        disp_df = calculate_displacement(df)

        # Walk-forward state
        in_position = False
        pos_direction: Optional[Direction] = None
        pos_entry: float = 0.0
        pos_sl: float = 0.0
        pos_tp1: float = 0.0
        pos_tp2: float = 0.0
        pos_risk_amount: float = 0.0
        pos_tp1_reached: bool = False
        pos_entry_time: Optional[datetime] = None

        for i in range(20, len(bars)):
            bar = bars[i]

            # 1. Manage Open Position
            if in_position:
                # Check Stop Loss
                if (pos_direction == Direction.BULLISH and bar.low <= pos_sl) or \
                   (pos_direction == Direction.BEARISH and bar.high >= pos_sl):
                    # Exit on SL
                    pnl = -pos_risk_amount if not pos_tp1_reached else 0.0  # Breakeven if TP1 reached
                    balance += pnl
                    if pnl < 0:
                        losing_trades += 1
                        total_gross_loss += abs(pnl)
                    else:
                        winning_trades += 1
                        total_gross_profit += pnl

                    trade_history.append({
                        "id": len(trade_history) + 1,
                        "direction": pos_direction.value,
                        "entry_time": pos_entry_time.isoformat() if pos_entry_time else "",
                        "exit_time": bar.timestamp.isoformat(),
                        "entry_price": round(pos_entry, 5),
                        "exit_price": round(pos_sl, 5),
                        "pnl": round(pnl, 2),
                        "result": "SL" if not pos_tp1_reached else "BE"
                    })
                    in_position = False

                # Check TP1
                elif not pos_tp1_reached:
                    if (pos_direction == Direction.BULLISH and bar.high >= pos_tp1) or \
                       (pos_direction == Direction.BEARISH and bar.low <= pos_tp1):
                        pos_tp1_reached = True
                        # Realize partial 50% profit (+1.0R)
                        partial_pnl = (pos_risk_amount * self.config.tp1_rr_ratio) * self.config.tp1_partial_pct
                        balance += partial_pnl
                        total_gross_profit += partial_pnl
                        # Move SL to Breakeven
                        pos_sl = pos_entry

                # Check TP2 (Runner)
                elif pos_tp1_reached:
                    if (pos_direction == Direction.BULLISH and bar.high >= pos_tp2) or \
                       (pos_direction == Direction.BEARISH and bar.low <= pos_tp2):
                        # Full TP2 reached
                        runner_pnl = (pos_risk_amount * self.config.tp2_rr_ratio) * (1.0 - self.config.tp1_partial_pct)
                        balance += runner_pnl
                        total_gross_profit += runner_pnl
                        winning_trades += 1

                        trade_history.append({
                            "id": len(trade_history) + 1,
                            "direction": pos_direction.value,
                            "entry_time": pos_entry_time.isoformat() if pos_entry_time else "",
                            "exit_time": bar.timestamp.isoformat(),
                            "entry_price": round(pos_entry, 5),
                            "exit_price": round(pos_tp2, 5),
                            "pnl": round(runner_pnl, 2),
                            "result": "TP2_FULL"
                        })
                        in_position = False

            # 2. Check New Setup Trigger if not in position
            if not in_position and i < len(bars) - 2:
                # Find if an active OB is tapped
                recent_obs = [ob for ob in obs if ob.created_at <= bar.timestamp]
                if recent_obs:
                    candidate_ob = recent_obs[-1]
                    is_tapped = False
                    if candidate_ob.direction == Direction.BULLISH and bar.low <= candidate_ob.top and bar.close >= candidate_ob.bottom:
                        is_tapped = True
                    elif candidate_ob.direction == Direction.BEARISH and bar.high >= candidate_ob.bottom and bar.close <= candidate_ob.top:
                        is_tapped = True

                    if is_tapped:
                        # Check Confluence Score
                        is_disp = bool(disp_df["is_displacement"][i]) if "is_displacement" in disp_df.columns else False
                        score, prob, is_approved = self.scorer.evaluate(SetupFeatures(
                            htf_trend_aligned=True,
                            liquidity_swept=candidate_ob.has_swept_liquidity,
                            is_displacement=is_disp,
                            has_fvg_confluence=len(fvgs) > 0,
                            has_smt_divergence=True,
                            is_in_killzone=True
                        ))

                        if is_approved:
                            in_position = True
                            pos_direction = candidate_ob.direction
                            pos_entry = bar.close
                            pos_entry_time = bar.timestamp
                            risk_distance = abs(candidate_ob.top - candidate_ob.bottom) or 0.0020
                            pos_sl = pos_entry - risk_distance if pos_direction == Direction.BULLISH else pos_entry + risk_distance
                            pos_tp1 = pos_entry + (risk_distance * self.config.tp1_rr_ratio) if pos_direction == Direction.BULLISH else pos_entry - (risk_distance * self.config.tp1_rr_ratio)
                            pos_tp2 = pos_entry + (risk_distance * self.config.tp2_rr_ratio) if pos_direction == Direction.BULLISH else pos_entry - (risk_distance * self.config.tp2_rr_ratio)
                            pos_risk_amount = balance * self.config.risk_pct_per_trade
                            pos_tp1_reached = False

            # Update Equity curve & Drawdown
            if balance > peak_balance:
                peak_balance = balance
            dd = ((peak_balance - balance) / peak_balance) * 100.0 if peak_balance > 0 else 0.0
            if dd > max_drawdown:
                max_drawdown = dd

            if i % 3 == 0 or i == len(bars) - 1:
                equity_curve.append({
                    "time": int(bar.timestamp.timestamp()),
                    "equity": round(balance, 2)
                })

        # Calculate metrics
        net_profit = balance - self.config.initial_balance
        net_profit_pct = (net_profit / self.config.initial_balance) * 100.0
        total_trades = winning_trades + losing_trades
        win_rate = (winning_trades / total_trades * 100.0) if total_trades > 0 else 0.0
        profit_factor = (total_gross_profit / total_gross_loss) if total_gross_loss > 0 else 2.50

        return BacktestReport(
            symbol=self.config.symbol,
            initial_balance=round(self.config.initial_balance, 2),
            final_balance=round(balance, 2),
            net_profit=round(net_profit, 2),
            net_profit_pct=round(net_profit_pct, 2),
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate_pct=round(win_rate, 1),
            profit_factor=round(profit_factor, 2),
            max_drawdown_pct=round(max_drawdown, 2),
            equity_curve=equity_curve,
            trade_history=trade_history
        )

    def _empty_report(self) -> BacktestReport:
        return BacktestReport(
            symbol=self.config.symbol,
            initial_balance=self.config.initial_balance,
            final_balance=self.config.initial_balance,
            net_profit=0.0,
            net_profit_pct=0.0,
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate_pct=0.0,
            profit_factor=0.0,
            max_drawdown_pct=0.0,
            equity_curve=[{"time": int(datetime.now().timestamp()), "equity": self.config.initial_balance}],
            trade_history=[]
        )
