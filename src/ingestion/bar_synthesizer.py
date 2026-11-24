from datetime import datetime, timezone, timedelta
from typing import Callable, Optional, List
from src.common.types import OHLCVBar, TimeFrame


TIMEFRAME_MINUTES = {
    TimeFrame.M1: 1,
    TimeFrame.M5: 5,
    TimeFrame.M15: 15,
    TimeFrame.H1: 60,
    TimeFrame.H4: 240,
    TimeFrame.D1: 1440,
}


def get_bar_bucket_start(dt: datetime, tf_minutes: int) -> datetime:
    """Returns the UTC start timestamp of the bucket that contains dt."""
    dt_utc = dt.astimezone(timezone.utc)
    epoch_minutes = int(dt_utc.timestamp()) // 60
    bucket_start_epoch_minutes = (epoch_minutes // tf_minutes) * tf_minutes
    return datetime.fromtimestamp(bucket_start_epoch_minutes * 60, tz=timezone.utc)


class BarSynthesizer:
    """
    Lookahead-free bar builder that aggregates M1 bars into Higher Timeframe (M5, M15, H1, H4, D1).
    A bar is only emitted via on_close callback when a tick/bar from a SUBSEQUENT period arrives.
    """

    def __init__(
        self,
        target_timeframe: TimeFrame,
        on_close: Optional[Callable[[OHLCVBar], None]] = None
    ):
        self.target_timeframe = target_timeframe
        self.interval_minutes = TIMEFRAME_MINUTES[target_timeframe]
        self.on_close = on_close
        self.current_bucket_start: Optional[datetime] = None
        self.accumulated_bars: List[OHLCVBar] = []

    def feed_m1(self, bar: OHLCVBar) -> Optional[OHLCVBar]:
        """
        Feeds an M1 bar. If the bar belongs to a new bucket, the previous bucket is closed and emitted.
        """
        bucket_start = get_bar_bucket_start(bar.timestamp, self.interval_minutes)

        closed_bar: Optional[OHLCVBar] = None

        if self.current_bucket_start is not None and bucket_start > self.current_bucket_start:
            # The current bucket has completely finished! Synthesize and close.
            closed_bar = self._synthesize_current()
            if self.on_close and closed_bar:
                self.on_close(closed_bar)
            self.accumulated_bars = []

        self.current_bucket_start = bucket_start
        self.accumulated_bars.append(bar)
        return closed_bar

    def _synthesize_current(self) -> Optional[OHLCVBar]:
        if not self.accumulated_bars or self.current_bucket_start is None:
            return None

        first = self.accumulated_bars[0]
        last = self.accumulated_bars[-1]

        high = max(b.high for b in self.accumulated_bars)
        low = min(b.low for b in self.accumulated_bars)
        volume = sum(b.volume for b in self.accumulated_bars)

        return OHLCVBar(
            symbol=first.symbol,
            timeframe=self.target_timeframe,
            timestamp=self.current_bucket_start,
            open=first.open,
            high=high,
            low=low,
            close=last.close,
            volume=volume
        )
