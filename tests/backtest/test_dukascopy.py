import lzma
import struct
import urllib.error
from datetime import date, datetime, timezone

import pytest

from src.backtest.market_data import dukascopy as dk


def _bi5(rows):
    raw = b"".join(struct.pack(">5if", *r) for r in rows)
    return lzma.compress(raw, format=lzma.FORMAT_ALONE)


def test_decode_oclh_order():
    # Dukascopy kayıt sırası: zaman, open, CLOSE, LOW, HIGH, hacim
    raw = _bi5([(60, 110000, 110010, 109990, 110020, 5.0)])
    df = dk.decode_day(raw, "EURUSD", date(2026, 3, 2))
    row = df.row(0, named=True)
    assert row["ts"] == datetime(2026, 3, 2, 0, 1, tzinfo=timezone.utc)
    assert (row["open"], row["high"], row["low"], row["close"]) == pytest.approx((1.1, 1.1002, 1.0999, 1.1001))
    assert row["volume"] == pytest.approx(5.0)


@pytest.mark.parametrize("sym,raw_price,expected", [
    ("EURUSD", 110000, 1.1), ("GBPUSD", 131000, 1.31), ("USDJPY", 159250, 159.25),
    ("XAUUSD", 3588436, 3588.436), ("NAS100", 26285840, 26285.84),
])
def test_point_sizes_fx_jpy_xau_nas(sym, raw_price, expected):
    raw = _bi5([(0, raw_price, raw_price, raw_price, raw_price, 1.0)])
    df = dk.decode_day(raw, sym, date(2026, 3, 2))
    assert df["close"][0] == pytest.approx(expected)


def test_month_zero_based_and_alias():
    assert dk.day_url("EURUSD", date(2026, 1, 5), "BID").endswith("/EURUSD/2026/00/05/BID_candles_min_1.bi5")
    assert "/USATECHIDXUSD/2026/10/26/ASK_candles_min_1.bi5" in dk.day_url("NAS100", date(2026, 11, 26), "ASK")


def test_html_body_raises():
    with pytest.raises(dk.DataUnavailable):
        dk.decode_day(b"<html>503 Service Unavailable</html>", "EURUSD", date(2026, 3, 2))


def test_empty_body_is_empty_frame():
    df = dk.decode_day(b"", "EURUSD", date(2026, 3, 7))
    assert df.height == 0 and df.columns == list(dk.COLUMNS)


class _Resp:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _http_error(code):
    return urllib.error.HTTPError("u", code, "err", {}, None)


def test_retry_503_then_ok():
    calls, sleeps = [], []

    def opener(req, timeout=None):
        calls.append(1)
        if len(calls) < 3:
            raise _http_error(503)
        return _Resp(b"abc")

    assert dk.fetch_day("EURUSD", date(2026, 3, 2), "BID", opener=opener, sleep=sleeps.append) == b"abc"
    assert len(calls) == 3 and sleeps == [2, 4]


def test_gives_up_after_5():
    sleeps = []

    def opener(req, timeout=None):
        raise _http_error(503)

    with pytest.raises(dk.DataUnavailable):
        dk.fetch_day("EURUSD", date(2026, 3, 2), "BID", opener=opener, sleep=sleeps.append)
    assert sleeps == [2, 4, 8, 16]


def test_404_means_no_data():
    def opener(req, timeout=None):
        raise _http_error(404)

    assert dk.fetch_day("EURUSD", date(2026, 3, 7), "BID", opener=opener, sleep=lambda s: None) == b""


def test_html_200_body_is_retried():
    calls = []

    def opener(req, timeout=None):
        calls.append(1)
        return _Resp(b"<html>busy</html>" if len(calls) == 1 else b"ok")

    assert dk.fetch_day("EURUSD", date(2026, 3, 2), "BID", opener=opener, sleep=lambda s: None) == b"ok"


def test_single_attempt_mode_does_not_sleep():
    sleeps = []

    def opener(req, timeout=None):
        raise _http_error(503)

    with pytest.raises(dk.DataUnavailable):
        dk.fetch_day("EURUSD", date(2026, 3, 2), "BID", opener=opener, sleep=sleeps.append, attempts=1)
    assert sleeps == []
