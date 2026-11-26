import pickle, sys
sys.path.insert(0, "/opt/data/cache/scratch/sin")
from bt_run import simulate, stats, D
allsig = pickle.load(open("/opt/data/cache/scratch/sin/bt_sigs.pkl", "rb"))
for name, f in {"trend_only(her_bar)": {"min": 0}, "random_yon(her_bar)": {"min": 0, "rand": True},
                "v1>=75 random_yon": {"rand": True}, "v1>=60(setup)": {"min": 60}, "v1>=85": {"min": 85}, "v1>=95": {"min": 95}}.items():
    for m in ["M0_sabit", "M1_atr"]:
        tr = []
        for s in D: tr += simulate(s, allsig[s], m, f)
        print(name, m, stats(tr))
