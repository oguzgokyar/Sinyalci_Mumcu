"""Yahoo 15m (60g) verisini indirir, H1'e toplar ve pickle olarak saklar."""
import json, urllib.request, pickle, time
from datetime import datetime, timezone
from collections import OrderedDict

SYMS = {"EURUSD": "EURUSD%3DX", "GBPUSD": "GBPUSD%3DX", "USDJPY": "JPY%3DX", "XAUUSD": "GC%3DF"}
OUT = "/opt/data/cache/scratch/sin/bt_data.pkl"

def fetch(ysym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ysym}?interval=15m&range=60d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    d = json.loads(urllib.request.urlopen(req, timeout=20).read())["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    bars = []
    for i, ts in enumerate(d["timestamp"]):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        bars.append({"t": datetime.fromtimestamp(ts, timezone.utc), "o": o, "h": h, "l": l, "c": c})
    return bars

def to_h1(m15):
    groups = OrderedDict()
    for b in m15:
        k = b["t"].replace(minute=0, second=0, microsecond=0)
        groups.setdefault(k, []).append(b)
    h1 = []
    for k, g in groups.items():
        h1.append({"t": k, "o": g[0]["o"], "h": max(x["h"] for x in g), "l": min(x["l"] for x in g), "c": g[-1]["c"], "n": len(g)})
    return h1

data = {}
for s, y in SYMS.items():
    m15 = fetch(y)
    data[s] = {"m15": m15, "h1": to_h1(m15)}
    print(s, len(m15), len(data[s]["h1"]), m15[0]["t"], m15[-1]["t"], round(m15[-1]["c"], 5))
    time.sleep(1)
pickle.dump(data, open(OUT, "wb"))
