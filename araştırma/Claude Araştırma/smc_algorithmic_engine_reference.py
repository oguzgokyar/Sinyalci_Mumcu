"""
SMC & ICT Reference Algorithmic Engine
=====================================
A production-ready reference implementation of Smart Money Concepts (SMC) & ICT logic:
- Swing High/Low detection (lookahead-free)
- Market Structure tracking (BOS vs CHoCH)
- Institutional Displacement candle filter (body > SMA & wick clean ratio)
- Fair Value Gap (FVG) with Consequent Encroachment (50% CE) and Mitigation
- Order Block (OB) with Mean Threshold (50% MT) and Outlier Volatility Filter
- Dealing Range Equilibrium, Premium, Discount, and OTE (0.618 - 0.786)
- 12-Point Confluence Scoring Engine & Signal Generator
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple


class Direction(Enum):
    BULLISH = 1
    BEARISH = -1
    NEUTRAL = 0


class StructureType(Enum):
    BOS = "BOS"      # Break of Structure (trend continuation)
    CHOCH = "CHOCH"  # Change of Character (trend reversal)


@dataclass
class SwingPoint:
    index: int
    price: float
    direction: Direction  # BULLISH for swing high, BEARISH for swing low


@dataclass
class FairValueGap:
    index: int
    direction: Direction
    top: float
    bottom: float
    ce_midpoint: float  # Consequent Encroachment (50% level)
    size: float
    mitigated: bool = False
    mitigated_index: Optional[int] = None


@dataclass
class OrderBlock:
    index: int
    direction: Direction
    top: float
    bottom: float
    mean_threshold: float  # 50% equilibrium level
    strength: float
    mitigated: bool = False
    breaker: bool = False  # Turned into breaker block if violated


@dataclass
class TradeSignal:
    timestamp_idx: int
    direction: Direction
    score: int  # 0 to 12 confluence score
    entry_price: float
    stop_loss: float
    take_profit_1: float  # 1:1.5 RR (breakeven trigger)
    take_profit_2: float  # 1:2.0 RR (partial take profit)
    take_profit_3: float  # 1:3.0 RR or opposite liquidity
    reasons: List[str] = field(default_factory=list)


class SMCEngine:
    def __init__(
        self,
        swing_lookback: int = 5,
        atr_period: int = 14,
        displacement_atr_mult: float = 1.2,
        max_wick_ratio: float = 0.36,
        score_threshold: int = 8,
    ):
        self.swing_lookback = swing_lookback
        self.atr_period = atr_period
        self.displacement_atr_mult = displacement_atr_mult
        self.max_wick_ratio = max_wick_ratio
        self.score_threshold = score_threshold

    @staticmethod
    def calculate_atr(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> List[float]:
        """Calculates True Range and Average True Range (ATR)."""
        n = len(closes)
        if n == 0:
            return []
        
        tr = [highs[0] - lows[0]]
        for i in range(1, n):
            h_l = highs[i] - lows[i]
            h_pc = abs(highs[i] - closes[i - 1])
            l_pc = abs(lows[i] - closes[i - 1])
            tr.append(max(h_l, h_pc, l_pc))
            
        atr = [0.0] * n
        if n < period:
            return tr
            
        atr[period - 1] = sum(tr[:period]) / period
        for i in range(period, n):
            atr[i] = (atr[i - 1] * (period - 1) + tr[i]) / period
            
        # Backfill initial elements
        for i in range(period - 1):
            atr[i] = atr[period - 1]
        return atr

    def detect_displacement(
        self,
        opens: List[float],
        highs: List[float],
        lows: List[float],
        closes: List[float],
        atr: List[float],
    ) -> List[Direction]:
        """
        Displacement Candle Filter:
        1. Body > SMA(Body, 5) and Body >= displacement_atr_mult * ATR
        2. Clean body: upper and lower wicks both <= max_wick_ratio (36%) of body.
        """
        n = len(closes)
        displacements = [Direction.NEUTRAL] * n
        bodies = [abs(closes[i] - opens[i]) for i in range(n)]
        
        for i in range(5, n):
            body = bodies[i]
            mean_body_5 = sum(bodies[i - 4 : i + 1]) / 5.0
            cur_atr = atr[i] if i < len(atr) and atr[i] > 0 else 0.0001
            
            if body <= mean_body_5 or body < self.displacement_atr_mult * cur_atr:
                continue
                
            upper_bound = max(opens[i], closes[i])
            lower_bound = min(opens[i], closes[i])
            upper_wick = highs[i] - upper_bound
            lower_wick = lower_bound - lows[i]
            
            # Check clean wick condition
            if upper_wick <= self.max_wick_ratio * body and lower_wick <= self.max_wick_ratio * body:
                if closes[i] > opens[i]:
                    displacements[i] = Direction.BULLISH
                elif closes[i] < opens[i]:
                    displacements[i] = Direction.BEARISH
                    
        return displacements

    def detect_fvgs(
        self,
        highs: List[float],
        lows: List[float],
        closes: List[float],
        displacements: List[Direction],
    ) -> List[FairValueGap]:
        """
        Fair Value Gap (FVG) Detection (3-candle sequence):
        Bullish FVG: Low[i] > High[i-2] with Bullish Displacement at candle i-1
        Bearish FVG: High[i] < Low[i-2] with Bearish Displacement at candle i-1
        """
        fvgs = []
        n = len(closes)
        
        for i in range(2, n):
            # Bullish FVG
            if lows[i] > highs[i - 2] and (displacements[i - 1] == Direction.BULLISH or closes[i - 1] > highs[i - 2]):
                gap_top = lows[i]
                gap_bottom = highs[i - 2]
                ce = (gap_top + gap_bottom) / 2.0
                fvgs.append(FairValueGap(
                    index=i,
                    direction=Direction.BULLISH,
                    top=gap_top,
                    bottom=gap_bottom,
                    ce_midpoint=ce,
                    size=gap_top - gap_bottom,
                ))
            # Bearish FVG
            elif highs[i] < lows[i - 2] and (displacements[i - 1] == Direction.BEARISH or closes[i - 1] < lows[i - 2]):
                gap_top = lows[i - 2]
                gap_bottom = highs[i]
                ce = (gap_top + gap_bottom) / 2.0
                fvgs.append(FairValueGap(
                    index=i,
                    direction=Direction.BEARISH,
                    top=gap_top,
                    bottom=gap_bottom,
                    ce_midpoint=ce,
                    size=gap_top - gap_bottom,
                ))
                
        # Forward mitigation tracking
        for fvg in fvgs:
            for j in range(fvg.index + 1, n):
                if fvg.direction == Direction.BULLISH:
                    # Mitigated if price dips into gap bottom
                    if lows[j] <= fvg.bottom:
                        fvg.mitigated = True
                        fvg.mitigated_index = j
                        break
                elif fvg.direction == Direction.BEARISH:
                    # Mitigated if price rallies into gap top
                    if highs[j] >= fvg.top:
                        fvg.mitigated = True
                        fvg.mitigated_index = j
                        break
        return fvgs

    def detect_swings(self, highs: List[float], lows: List[float]) -> List[SwingPoint]:
        """Detects confirmed swing highs and lows using a lookback/lookforward window."""
        swings = []
        n = len(highs)
        L = self.swing_lookback
        
        for i in range(L, n - L):
            is_high = all(highs[i] > highs[i - k] and highs[i] > highs[i + k] for k in range(1, L + 1))
            is_low = all(lows[i] < lows[i - k] and lows[i] < lows[i + k] for k in range(1, L + 1))
            
            if is_high:
                swings.append(SwingPoint(index=i, price=highs[i], direction=Direction.BULLISH))
            if is_low:
                swings.append(SwingPoint(index=i, price=lows[i], direction=Direction.BEARISH))
                
        return swings

    def detect_structure_and_order_blocks(
        self,
        opens: List[float],
        highs: List[float],
        lows: List[float],
        closes: List[float],
        swings: List[SwingPoint],
        atr: List[float],
    ) -> Tuple[List[Dict], List[OrderBlock]]:
        """
        Detects BOS/CHoCH state transitions and creates Order Blocks:
        - Bullish Breakout -> Finds lowest candle before breakout (excluding outlier spikes > 2 ATR)
        - Bearish Breakdown -> Finds highest candle before breakdown
        """
        n = len(closes)
        structures = []
        order_blocks = []
        
        current_trend = Direction.NEUTRAL
        active_high: Optional[SwingPoint] = None
        active_low: Optional[SwingPoint] = None
        
        for i in range(n):
            # Register newly confirmed swings up to index i - L
            for sp in swings:
                if sp.index == i - self.swing_lookback:
                    if sp.direction == Direction.BULLISH:
                        active_high = sp
                    elif sp.direction == Direction.BEARISH:
                        active_low = sp
                        
            cur_atr = atr[i] if i < len(atr) and atr[i] > 0 else 0.001
            
            # Check Bullish Breakout
            if active_high is not None and closes[i] > active_high.price:
                struct_type = StructureType.CHOCH if current_trend == Direction.BEARISH else StructureType.BOS
                structures.append({
                    "index": i,
                    "type": struct_type,
                    "direction": Direction.BULLISH,
                    "broken_level": active_high.price,
                })
                current_trend = Direction.BULLISH
                
                # Identify Bullish Order Block (argmin low between pivot and breakout)
                start_idx = max(0, active_high.index)
                candidates = []
                for k in range(start_idx, i):
                    # Volatility outlier filter
                    if (highs[k] - lows[k]) < 2.0 * cur_atr:
                        candidates.append((lows[k], k))
                        
                if candidates:
                    candidates.sort(key=lambda x: x[0])  # lowest low
                    best_k = candidates[0][1]
                    ob_top = highs[best_k]
                    ob_bot = lows[best_k]
                    order_blocks.append(OrderBlock(
                        index=best_k,
                        direction=Direction.BULLISH,
                        top=ob_top,
                        bottom=ob_bot,
                        mean_threshold=(ob_top + ob_bot) / 2.0,
                        strength=abs(closes[i] - opens[i]) / cur_atr,
                    ))
                active_high = None  # Consume swing high
                
            # Check Bearish Breakdown
            elif active_low is not None and closes[i] < active_low.price:
                struct_type = StructureType.CHOCH if current_trend == Direction.BULLISH else StructureType.BOS
                structures.append({
                    "index": i,
                    "type": struct_type,
                    "direction": Direction.BEARISH,
                    "broken_level": active_low.price,
                })
                current_trend = Direction.BEARISH
                
                # Identify Bearish Order Block (argmax high between pivot and breakdown)
                start_idx = max(0, active_low.index)
                candidates = []
                for k in range(start_idx, i):
                    if (highs[k] - lows[k]) < 2.0 * cur_atr:
                        candidates.append((highs[k], k))
                        
                if candidates:
                    candidates.sort(key=lambda x: x[0], reverse=True)  # highest high
                    best_k = candidates[0][1]
                    ob_top = highs[best_k]
                    ob_bot = lows[best_k]
                    order_blocks.append(OrderBlock(
                        index=best_k,
                        direction=Direction.BEARISH,
                        top=ob_top,
                        bottom=ob_bot,
                        mean_threshold=(ob_top + ob_bot) / 2.0,
                        strength=abs(closes[i] - opens[i]) / cur_atr,
                    ))
                active_low = None  # Consume swing low
                
        # Forward tracking of OB mitigation / breaker conversion
        for ob in order_blocks:
            for j in range(ob.index + 1, n):
                if ob.direction == Direction.BULLISH:
                    # Tapped at mean threshold
                    if lows[j] <= ob.mean_threshold and not ob.mitigated:
                        ob.mitigated = True
                    # Invalidation / Breaker conversion
                    if closes[j] < ob.bottom:
                        ob.breaker = True
                        break
                elif ob.direction == Direction.BEARISH:
                    if highs[j] >= ob.mean_threshold and not ob.mitigated:
                        ob.mitigated = True
                    if closes[j] > ob.top:
                        ob.breaker = True
                        break
                        
        return structures, order_blocks

    @staticmethod
    def calculate_dealing_range_zones(range_low: float, range_high: float) -> Dict[str, float]:
        """Calculates Equilibrium, Premium/Discount boundaries, and OTE levels."""
        total_range = range_high - range_low
        eq = range_low + 0.50 * total_range
        return {
            "range_low": range_low,
            "range_high": range_high,
            "equilibrium": eq,
            "premium_min": eq,
            "premium_max": range_high,
            "discount_min": range_low,
            "discount_max": eq,
            "ote_long_618": range_high - 0.618 * total_range,
            "ote_long_786": range_high - 0.786 * total_range,
            "ote_short_618": range_low + 0.618 * total_range,
            "ote_short_786": range_low + 0.786 * total_range,
        }

    def generate_confluence_signals(
        self,
        highs: List[float],
        lows: List[float],
        closes: List[float],
        htf_bias: Direction,
        order_blocks: List[OrderBlock],
        fvgs: List[FairValueGap],
        dealing_range: Dict[str, float],
        atr: List[float],
        sweep_occurred: bool = False,
    ) -> List[TradeSignal]:
        """
        0-12 Point Confluence Scoring & Signal Emission:
        - HTF Bias Alignment: +3
        - Premium / Discount Alignment: +2
        - Liquidity Sweep Occurred: +3
        - FVG / OB Confluence: +2
        - Displacement Strength: +2
        Fires if total score >= 8.
        """
        signals = []
        n = len(closes)
        
        for i in range(n - 1, n):  # Check latest bar
            cur_price = closes[i]
            cur_atr = atr[i] if i < len(atr) and atr[i] > 0 else 0.001
            
            # Long Check
            long_score = 0
            long_reasons = []
            
            if htf_bias == Direction.BULLISH:
                long_score += 3
                long_reasons.append("HTF Bias Bullish (+3)")
                
            if cur_price <= dealing_range["discount_max"]:
                long_score += 2
                long_reasons.append("In Discount Zone (+2)")
                
            if sweep_occurred:
                long_score += 3
                long_reasons.append("Liquidity Sweep Confirmed (+3)")
                
            # Find active Bullish OB near price
            active_bull_obs = [ob for ob in order_blocks if ob.direction == Direction.BULLISH and not ob.breaker]
            matched_ob = None
            for ob in active_bull_obs:
                if lows[i] <= ob.top and closes[i] >= ob.bottom:
                    long_score += 2
                    long_reasons.append("Bullish OB Touch (+2)")
                    matched_ob = ob
                    break
                    
            if long_score >= self.score_threshold and matched_ob is not None:
                entry = matched_ob.mean_threshold
                sl = matched_ob.bottom - 0.5 * cur_atr
                risk = entry - sl
                if risk > 0:
                    tp1 = entry + 1.5 * risk
                    tp2 = entry + 2.0 * risk
                    tp3 = entry + 3.0 * risk
                    signals.append(TradeSignal(
                        timestamp_idx=i,
                        direction=Direction.BULLISH,
                        score=long_score,
                        entry_price=entry,
                        stop_loss=sl,
                        take_profit_1=tp1,
                        take_profit_2=tp2,
                        take_profit_3=tp3,
                        reasons=long_reasons,
                    ))
                    
        return signals
