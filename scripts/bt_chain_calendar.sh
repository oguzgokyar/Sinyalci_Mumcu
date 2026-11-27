#!/usr/bin/env bash
# E14 → E17 → E18 sırayla (CPU: 2 çekirdek, canlı motorla paylaşılıyor). İlerleme data/bt_jobs/<id>.json
cd /opt/data/Sinyalci_Mumcu || exit 1
export PYTHONPATH=.
for spec in "E14 risk" "E17 correctness" "E18 correctness"; do
  set -- $spec; code=$1; kind=$2
  job="$code-$(date -u +%Y%m%d%H%M%S)-seq"
  .venv/bin/python - "$job" "$code" <<'EOF'
import json, sys
from datetime import datetime, timezone
from src.backtest.paths import jobs_dir
jobs_dir().mkdir(parents=True, exist_ok=True)
(jobs_dir() / f"{sys.argv[1]}.json").write_text(json.dumps({"job_id": sys.argv[1], "code": sys.argv[2], "status": "queued",
    "step": "sırada", "progress": 0.0, "created_at": datetime.now(timezone.utc).isoformat(), "holdout": False}))
EOF
  nice -n 15 .venv/bin/python -u scripts/bt.py compare bt/experiments/${code}_A.yaml bt/experiments/${code}_B.yaml \
      --code "$code" --kind "$kind" --report --job "$job" > "data/bt_jobs/$job.log" 2>&1
  echo "$code bitti: $(tail -c 300 data/bt_jobs/$job.log | tr '\n' ' ')"
done
