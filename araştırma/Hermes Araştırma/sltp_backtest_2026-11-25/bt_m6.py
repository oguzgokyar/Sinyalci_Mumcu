import pickle, sys
sys.path.insert(0, "/opt/data/cache/scratch/sin")
from bt_run import simulate, stats, D
allsig = pickle.load(open("/opt/data/cache/scratch/sin/bt_sigs.pkl", "rb"))
F = {"v1": {}, "v2": {"v2": True}, "v2+obGecerli": {"v2": True, "req": ["ob_valid"]},
     "v2+obGecerli+kz": {"v2": True, "req": ["ob_valid"], "kz": True},
     "v2+obGecerli+htf": {"v2": True, "req": ["ob_valid", "htf_ok"]},
     "v2+obGecerli+htf+kz": {"v2": True, "req": ["ob_valid", "htf_ok"], "kz": True}}
for name, f in F.items():
    tr = []; per = {}
    for s in D:
        ff = dict(f)
        t = simulate(s, allsig[s], "M6_bolge_capali", ff); per[s] = (stats(t).get("n"), stats(t).get("expR")); tr += t
    print(name, stats(tr), per)
