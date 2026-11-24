from datetime import datetime, timezone, timedelta
from src.common.types import OHLCVBar, TimeFrame
from src.ingestion.bar_synthesizer import BarSynthesizer


def test_m15_synthesis_triggers_only_on_close():
    closed_bars = []
    synthesizer = BarSynthesizer(
        target_timeframe=TimeFrame.M15,
        on_close=lambda b: closed_bars.append(b)
    )

    start = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)
    # Feed 14 M1 bars
    for i in range(14):
        synthesizer.feed_m1(OHLCVBar(
            symbol="EURUSD",
            timeframe=TimeFrame.M1,
            timestamp=start + timedelta(minutes=i),
            open=1.0500 + i * 0.0001,
            high=1.0510 + i * 0.0001,
            low=1.0495 + i * 0.0001,
            close=1.0505 + i * 0.0001,
            volume=10.0
        ))
    assert len(closed_bars) == 0  # 15. dakika dolmadan bar kapanmamalı!

    # 15. dakika barı gelir (10:14:00)
    synthesizer.feed_m1(OHLCVBar(
        symbol="EURUSD",
        timeframe=TimeFrame.M1,
        timestamp=start + timedelta(minutes=14),
        open=1.0514,
        high=1.0530,
        low=1.0500,
        close=1.0525,
        volume=15.0
    ))
    # Henüz 10:15 tamamlanma sınırının dışına çıkılmadı
    assert len(closed_bars) == 0

    # 16. dakikanın barı geldiğinde (10:15:00) -> 10:00-10:15 barı resmen kesinleşir ve kapatılır
    synthesizer.feed_m1(OHLCVBar(
        symbol="EURUSD",
        timeframe=TimeFrame.M1,
        timestamp=start + timedelta(minutes=15),
        open=1.0525,
        high=1.0528,
        low=1.0520,
        close=1.0522,
        volume=8.0
    ))
    assert len(closed_bars) == 1
    m15_bar = closed_bars[0]
    assert m15_bar.timeframe == TimeFrame.M15
    assert m15_bar.open == 1.0500
    assert m15_bar.high == 1.0530
    assert m15_bar.close == 1.0525
    assert m15_bar.volume == 155.0  # 14*10 + 15
