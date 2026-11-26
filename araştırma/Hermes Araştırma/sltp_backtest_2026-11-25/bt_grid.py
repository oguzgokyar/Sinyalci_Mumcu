import pickle, sys
sys.path.insert(0, "/opt/data/cache/scratch/sin")
from bt_run import simulate, stats, D

allsig = pickle.load(open("/opt/data/cache/scratch/sin/bt_sigs.pkl", "rb"))
METHODS = ["M0_sabit", "M1_atr", "M2_ob_piyasa", "M3_ob_proksimal_limit", "M4_ob_mt_limit", "M5_ob_piyasa_likTP"]
FILTERS = {
    "v1": {},
    "v2": {"v2": True},
    "v2+obGecerli": {"v2": True, "req": ["ob_valid"]},
    "v2+obGecerli+kz": {"v2": True, "req": ["ob_valid"], "kz": True},
    "v2+obGecerli+htf": {"v2": True, "req": ["ob_valid", "htf_ok"]},
    "v2+obGecerli+pd": {"v2": True, "req": ["ob_valid", "pd_ok"]},
    "v2+obGecerli+obFvg": {"v2": True, "req": ["ob_valid", "ob_fvg"]},
    "v2+obGecerli+htf+kz": {"v2": True, "req": ["ob_valid", "htf_ok"], "kz": True},
}
mode = sys.argv[1] if len(sys.argv) > 1 else "methods"
rows = []
if mode == "methods":
    for flt in ["v1", "v2", "v2+obGecerli"]:
        for m in METHODS:
            tr = []
            for s in D:
                tr += simulate(s, allsig[s], m, FILTERS[flt])
            rows.append((flt, m, stats(tr)))
else:
    for m in mode.split(","):
        for flt, f in FILTERS.items():
            tr = []
            per = {}
            for s in D:
                t = simulate(s, allsig[s], m, f)
                per[s] = stats(t).get("expR")
                tr += t
            rows.append((flt, m, stats(tr), per))
for r in rows:
    print(r)
