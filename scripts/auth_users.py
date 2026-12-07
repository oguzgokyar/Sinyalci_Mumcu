"""Kullanıcı yönetimi (sunucu kabuğundan). Şifreler ekrana basılmaz; yalnız --out dosyasına (0600) yazılır.

Örnekler:
  PYTHONPATH=. .venv/bin/python scripts/auth_users.py list
  PYTHONPATH=. .venv/bin/python scripts/auth_users.py create --username admin --role admin --out /tmp/x.json
  PYTHONPATH=. .venv/bin/python scripts/auth_users.py create --username uzman1 --pages cockpit,signals --out /tmp/x.json
  PYTHONPATH=. .venv/bin/python scripts/auth_users.py reset --username uzman1 --out /tmp/x.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from src.security.auth import generate_password
from src.security.permissions import PAGES
from src.security.users import get_store


def _append_secret(path: str, entry: dict) -> None:
    data = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    data.append(entry)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.chmod(path, 0o600)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["list", "create", "reset", "pages"])
    ap.add_argument("--username")
    ap.add_argument("--display-name", default="")
    ap.add_argument("--role", default="expert", choices=["admin", "expert"])
    ap.add_argument("--pages", default="", help=f"virgülle: {','.join(PAGES)}")
    ap.add_argument("--out", help="şifrenin yazılacağı 0600 JSON dosyası (zorunlu: create/reset)")
    a = ap.parse_args(argv)
    st = get_store()
    if a.cmd == "list":
        for u in st.list_users():
            print(f"{u['id']:>3} {u['username']:<16} {u['role']:<6} {'aktif' if u['active'] else 'pasif':<6} "
                  f"sayfalar={','.join(u['pages']) if u['role'] != 'admin' else 'tümü'}")
        return 0
    if not a.username:
        ap.error("--username gerekli")
    pages = [p.strip() for p in a.pages.split(",") if p.strip()]
    if a.cmd == "pages":
        row = st.find_by_username(a.username)
        if row is None:
            print("kullanıcı yok", file=sys.stderr)
            return 1
        st.update_user(row["id"], pages=pages)
        print(f"{a.username}: sayfalar güncellendi")
        return 0
    if not a.out:
        ap.error("--out gerekli (şifre ekrana basılmaz)")
    pw = generate_password()
    if a.cmd == "create":
        u = st.create_user(a.username, pw, role=a.role, display_name=a.display_name or a.username, pages=pages)
    else:
        row = st.find_by_username(a.username)
        if row is None:
            print("kullanıcı yok", file=sys.stderr)
            return 1
        st.set_password(row["id"], pw)
        u = st.get_user(row["id"])
    assert u is not None
    _append_secret(a.out, {"username": u["username"], "password": pw, "role": u["role"],
                           "display_name": u["display_name"], "pages": u["pages"]})
    print(f"{a.cmd}: {u['username']} ({u['role']}) — şifre {a.out} dosyasına yazıldı")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
