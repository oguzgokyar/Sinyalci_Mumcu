from enum import Enum
from datetime import datetime
from pydantic import BaseModel, Field, model_validator


class TimeFrame(str, Enum):
    M1 = "M1"
    M5 = "M5"
    M15 = "M15"
    H1 = "H1"
    H4 = "H4"
    D1 = "D1"


class Direction(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"


class FSMState(str, Enum):
    BOOT = "BOOT"
    SCAN_BIAS = "SCAN_BIAS"
    POI_MAPPING = "POI_MAPPING"
    WAIT_POI_TAP = "WAIT_POI_TAP"
    LTF_CONFIRMATION = "LTF_CONFIRMATION"
    AI_VALIDATION = "AI_VALIDATION"
    ORDER_DISPATCH = "ORDER_DISPATCH"
    PENDING_ACTIVE = "PENDING_ACTIVE"
    IN_POSITION = "IN_POSITION"
    RISK_FREE_SCALE = "RISK_FREE_SCALE"
    RUNNER_TRAIL = "RUNNER_TRAIL"
    POST_TRADE = "POST_TRADE"


class OHLCVBar(BaseModel):
    symbol: str
    timeframe: TimeFrame
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    is_open: bool = False

    @model_validator(mode="after")
    def validate_high_low(self):
        if self.high < self.low:
            raise ValueError(f"High ({self.high}) cannot be lower than Low ({self.low})")
        return self


class FVG(BaseModel):
    symbol: str
    timeframe: TimeFrame
    direction: Direction
    top: float
    bottom: float
    created_at: datetime
    mitigated: bool = False
    mitigated_at: datetime | None = None

    @property
    def consequent_encroachment(self) -> float:
        return (self.top + self.bottom) / 2.0


class OrderBlock(BaseModel):
    symbol: str
    timeframe: TimeFrame
    direction: Direction
    top: float
    bottom: float
    open_price: float
    close_price: float
    created_at: datetime
    has_swept_liquidity: bool = False
    is_extreme: bool = False
    is_decisional: bool = False
    mitigated: bool = False
    invalidated: bool = False

    @property
    def mean_threshold(self) -> float:
        return (self.open_price + self.close_price) / 2.0


class SwingPoint(BaseModel):
    symbol: str
    timeframe: TimeFrame
    direction: Direction  # BULLISH for Swing Low, BEARISH for Swing High
    price: float
    index: int
    timestamp: datetime
    is_swept: bool = False
