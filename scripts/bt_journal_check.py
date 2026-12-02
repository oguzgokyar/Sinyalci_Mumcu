"""V5 parite kontrolü: bir günün karar günlüğünü aynı çekirdekle yeniden puanlar.
Telegram uyarısı yalnızca --telegram ile gönderilir (gece cron'u kurulu değil; elle çalıştırma sessizdir).

  PYTHONPATH=. .venv/bin/python scripts/bt_journal_check.py                       # dün (UTC), mesaj yok
  PYTHONPATH=. .venv/bin/python scripts/bt_journal_check.py --day 2026-11-27 --telegram
Sonuç data/journal/check_<gün>.json dosyasına yazılır (Backtest Lab durum şeridi okur).
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.backtest.journal_check import check_file  # noqa: E402
from src.backtest.paths import journal_dir  # noqa: E402


def _telegram(text: str) -> None:
    env = {}
    p = Path("/opt/data/.env")
    if p.exists():
        for line in p.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    tok, chat = env.get("TELEGRAM_BOT_TOKEN"), env.get("TELEGRAM_HOME_CHANNEL")
    if not tok or not chat:
        print("Telegram ayarı yok; uyarı gönderilmedi.")
        return
    data = {"chat_id": chat, "text": text}
    if env.get("TELEGRAM_HOME_CHANNEL_THREAD_ID"):
        data["message_thread_id"] = env["TELEGRAM_HOME_CHANNEL_THREAD_ID"]
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage",
                                 data=urllib.parse.urlencode(data).encode())
    with urllib.request.urlopen(req, timeout=20) as r:
        print("Telegram:", json.loads(r.read()).get("ok"))


def _live_exp_cfg():
    """state.exp_cfg taşımayan eski günlükler için canlı zincir ayarı (salt okunur; yoksa/bozuksa None)."""
    import sqlite3
    from src.common.settings_schema import ChainExperimentConfig
    db_path = os.environ.get("SINYALCI_SQLITE_PATH") or str(ROOT / "data" / "sinyalci.db")
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            row = con.execute("SELECT value FROM system_kv WHERE key = 'chain_experiment_config'").fetchone()
        finally:
            con.close()
        return ChainExperimentConfig.model_validate_json(row[0]) if row and row[0] else None
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=(datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d"))
    ap.add_argument("--telegram", action="store_true", help="sapma varsa Telegram uyarısı gönder (varsayılan: gönderme)")
    ap.add_argument("--no-telegram", action="store_true", help="eski bayrak; artık varsayılan davranış")
    a = ap.parse_args()
    f = journal_dir() / f"{a.day}.jsonl.gz"
    if not f.exists():
        rep = {"file": str(f), "ok": False, "error": "günlük dosyası yok", "records": 0, "candidates": 0, "mismatches": []}
    else:
        rep = check_file(f, exp_cfg=_live_exp_cfg())
    rep["day"], rep["checked_at"] = a.day, datetime.now(timezone.utc).isoformat()
    out = journal_dir() / f"check_{a.day}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str))
    print(json.dumps({k: rep.get(k) for k in ("day", "ok", "records", "candidates", "skipped_no_cfg")} | {"mismatch": len(rep["mismatches"])},
                     ensure_ascii=False))
    if not rep["ok"] and a.telegram and not a.no_telegram:
        first = rep["mismatches"][0] if rep["mismatches"] else {}
        _telegram(f"⚠️ Sinyalci V5 parite kontrolü {a.day}: {len(rep['mismatches'])} sapma / {rep['candidates']} aday"
                  f"{' · ilk: ' + first['symbol'] + ' ' + ','.join(first['fields']) if first else ' · ' + rep.get('error', '')}")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
