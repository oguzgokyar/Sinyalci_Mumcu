"""HistData.com — HistData kaynağının testleri (ağ yok)."""
import io
import zipfile
from datetime import date, datetime, timezone

import polars as pl
import pytest

from src.backtest.market_data import histdata as hd


def _zip(name: str, text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, text)
        z.writestr("readme.txt", "x")
    return buf.getvalue()


PAGE = """<form id="file_down" method="post" action="get.php">
<input type="hidden" name="tk" id="tk" value="abc123" />
<input type="hidden" name="date" id="date" value="2024" />
<input type="hidden" name="datemonth" id="datemonth" value="2024" />
<input type="hidden" name="platform" id="platform" value="ASCII" />
<input type="hidden" name="timeframe" id="timeframe" value="M1" />
<input type="hidden" name="fxpair" id="fxpair" value="XAUUSD" />
</form><a id="a_file">HISTDATA_COM_ASCII_XAUUSD_M1_2024.zip</a>"""


def test_page_url_past_year_is_yearly_and_alias():
    assert hd.page_url("XAUUSD", 2024, today=date(2026, 11, 27)).endswith("/ascii/1-minute-bar-quotes/xauusd/2024")
    assert hd.page_url("NAS100", 2023, today=date(2026, 11, 27)).endswith("/nsxusd/2023")


def test_page_url_current_year_is_monthly():
    assert hd.page_url("EURUSD", 2026, 3, today=date(2026, 11, 27)).endswith("/eurusd/2026/3")
    with pytest.raises(ValueError):
        hd.page_url("EURUSD", 2026, today=date(2026, 11, 27))  # içinde bulunulan yıl ay ister


def test_parse_form_reads_hidden_fields():
    f = hd.parse_form(PAGE)
    assert f["tk"] == "abc123" and f["fxpair"] == "XAUUSD" and f["timeframe"] == "M1"


def test_parse_form_empty_token_raises():
    with pytest.raises(hd.DataUnavailable):
        hd.parse_form(PAGE.replace('value="abc123"', 'value=""'))


def test_parse_csv_new_york_wall_clock_to_utc_winter_and_summer():
    """HistData saatleri New York duvar saatidir (yaz saati DAHİL; belgedeki 'EST sabit' ifadesi
    veriyle çelişiyor: haftalık FX açılışı kışın da yazın da ham 17:00, Dukascopy paritesi Temmuz'da −60 dk)."""
    raw = ("20240102 180000;2062.5;2064.5;2062.4;2064.2;0\n"
           "20240701 170000;2330.0;2331.0;2329.0;2330.5;0\n")
    df = hd.parse_csv(raw.encode())
    assert df.columns == ["ts", "open", "high", "low", "close", "volume"]
    assert df["ts"].dtype == pl.Datetime("ms", "UTC")
    ts = df["ts"].to_list()
    assert ts[0] == datetime(2024, 1, 2, 23, 0, tzinfo=timezone.utc)   # EST = UTC−5
    assert ts[1] == datetime(2024, 7, 1, 21, 0, tzinfo=timezone.utc)   # EDT = UTC−4
    assert df["close"].to_list() == [2064.2, 2330.5]


def test_parse_csv_dst_transition_days():
    # 10 Mart 2024 (yaz saatine geçiş) ve 3 Kasım 2024 (kışa dönüş) Pazar akşamı açılışları
    df = hd.parse_csv(b"20240310 170000;1;1;1;1;0\n20241103 170000;2;2;2;2;0\n")
    assert df["ts"].to_list() == [datetime(2024, 3, 10, 21, 0, tzinfo=timezone.utc),
                                  datetime(2024, 11, 3, 22, 0, tzinfo=timezone.utc)]


def test_extract_csv_from_zip():
    z = _zip("DAT_ASCII_XAUUSD_M1_2024.csv", "20240102 180000;1;2;0.5;1.5;0\n")
    assert hd.extract_csv(z).startswith(b"20240102")


def test_extract_non_zip_raises():
    with pytest.raises(hd.DataUnavailable):
        hd.extract_csv(b"<html>hata</html>")


class _Resp:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_fetch_archive_posts_form_fields_with_referer():
    calls = []
    zbytes = _zip("DAT_ASCII_XAUUSD_M1_2024.csv", "20240102 180000;1;2;0.5;1.5;0\n")

    def opener(req, timeout=None):
        calls.append(req)
        return _Resp(PAGE.encode() if req.data is None else zbytes)

    csv = hd.fetch_archive("XAUUSD", 2024, opener=opener, today=date(2026, 11, 27), sleep=lambda s: None)
    assert csv.startswith(b"20240102")
    post = calls[1]
    assert post.full_url.endswith("/get.php")
    body = post.data.decode()
    assert "tk=abc123" in body and "fxpair=XAUUSD" in body
    assert post.get_header("Referer").endswith("/xauusd/2024")


def test_split_months():
    df = hd.parse_csv(b"20240131 180000;1;1;1;1;0\n20240131 190000;2;2;2;2;0\n")  # 23:00 ve 00:00 UTC (kış)
    parts = hd.split_months(df)
    assert sorted(parts) == [(2024, 1), (2024, 2)]
    assert parts[(2024, 2)].height == 1
