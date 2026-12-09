"""Kullanıcı, oturum ve giriş kayıtları deposu — ayrı SQLite (data/auth.db), canlı işlem DB'sine dokunmaz.

Yük: istek başına DB okuma yok (kullanıcı kaydı 5 sn RAM önbellekte); erişim kayıtları ve
oturum 'son görülme' RAM kuyruğunda toplanır, dakikalık döngüde toplu yazılır (flush()).
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.security.auth import hash_password, verify_password
from src.security.permissions import normalize_pages

LOCK_AFTER_FAILS = 5
LOCK_MINUTES = 10
RETENTION_LOGIN_DAYS = 90
RETENTION_ACCESS_DAYS = 30
USER_CACHE_TTL = 5.0

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL COLLATE NOCASE,
  pw_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin','expert')),
  display_name TEXT NOT NULL DEFAULT '',
  pages TEXT NOT NULL DEFAULT '[]',
  active INTEGER NOT NULL DEFAULT 1,
  session_version INTEGER NOT NULL DEFAULT 1,
  failed_count INTEGER NOT NULL DEFAULT 0,
  locked_until TEXT,
  created_at TEXT NOT NULL,
  last_login TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
  id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  ip TEXT, user_agent TEXT, device TEXT, os TEXT, browser TEXT, country TEXT, city TEXT,
  revoked INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS login_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, username_tried TEXT, user_id INTEGER, success INTEGER NOT NULL,
  reason TEXT, ip TEXT, user_agent TEXT, device TEXT, os TEXT, browser TEXT, country TEXT, city TEXT
);
CREATE INDEX IF NOT EXISTS ix_login_user ON login_events(user_id, ts);
CREATE TABLE IF NOT EXISTS access_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, user_id INTEGER, event TEXT NOT NULL, path TEXT, status INTEGER, ip TEXT
);
CREATE INDEX IF NOT EXISTS ix_access_user ON access_log(user_id, ts);
CREATE TABLE IF NOT EXISTS share_link (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  token TEXT NOT NULL, expires_at INTEGER NOT NULL, pages TEXT NOT NULL DEFAULT '[]',
  created_by INTEGER, created_at TEXT NOT NULL
);
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: Optional[datetime] = None) -> str:
    return (dt or _now()).isoformat(timespec="seconds")


def default_db_path() -> str:
    return os.environ.get("SINYALCI_AUTH_DB", "data/auth.db")


class UserStore:
    def __init__(self, path: Optional[str] = None):
        self.path = path or default_db_path()
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._user_cache: Dict[int, tuple] = {}
        self._pending_access: List[tuple] = []
        self._pending_seen: Dict[str, str] = {}
        with self._conn() as c:
            c.executescript(_SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        return c

    # ---------- kullanıcılar ----------
    @staticmethod
    def _public(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d.pop("pw_hash", None)
        d["pages"] = normalize_pages(json.loads(d.get("pages") or "[]"))
        d["active"] = bool(d["active"])
        return d

    def create_user(self, username: str, password: str, role: str = "expert", display_name: str = "",
                    pages: Optional[List[str]] = None) -> Dict[str, Any]:
        username = (username or "").strip()
        if not username or len(username) < 3 or not username.replace("_", "").replace(".", "").replace("-", "").isalnum():
            raise ValueError("Kullanıcı adı en az 3 karakter; harf, rakam, . _ - içerebilir")
        if role not in ("admin", "expert"):
            raise ValueError("Rol admin veya expert olmalı")
        if len(password or "") < 10:
            raise ValueError("Şifre en az 10 karakter olmalı")
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO users (username, pw_hash, role, display_name, pages, created_at) VALUES (?,?,?,?,?,?)",
                (username, hash_password(password), role, display_name or username,
                 json.dumps(normalize_pages(pages)), _iso()))
            uid = cur.lastrowid
        created = self.get_user(int(uid or 0))
        if created is None:
            raise RuntimeError("Kullanıcı oluşturulamadı")
        return created

    def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        with self._conn() as c:
            row = c.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        return self._public(row) if row else None

    def find_by_username(self, username: str) -> Optional[sqlite3.Row]:
        with self._conn() as c:
            return c.execute("SELECT * FROM users WHERE username=? COLLATE NOCASE", ((username or "").strip(),)).fetchone()

    def list_users(self) -> List[Dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM users ORDER BY role, username").fetchall()
            active = {r["user_id"]: r["n"] for r in c.execute(
                "SELECT user_id, COUNT(*) n FROM sessions WHERE revoked=0 AND last_seen>=? GROUP BY user_id",
                (_iso(_now() - timedelta(hours=12)),)).fetchall()}
            last = {}
            for r in c.execute(
                    "SELECT user_id, ts, ip, device, os, browser, country, city FROM login_events "
                    "WHERE success=1 AND id IN (SELECT MAX(id) FROM login_events WHERE success=1 GROUP BY user_id)"):
                last[r["user_id"]] = dict(r)
        out = []
        for r in rows:
            d = self._public(r)
            d["active_sessions"] = active.get(d["id"], 0)
            d["last_login_info"] = last.get(d["id"])
            out.append(d)
        return out

    def update_user(self, user_id: int, *, pages: Optional[List[str]] = None, active: Optional[bool] = None,
                    display_name: Optional[str] = None) -> Optional[Dict[str, Any]]:
        u = self.get_user(user_id)
        if not u:
            return None
        sets, args = [], []
        if pages is not None:
            sets.append("pages=?"); args.append(json.dumps(normalize_pages(pages)))
        if display_name is not None:
            sets.append("display_name=?"); args.append(display_name.strip() or u["username"])
        if active is not None:
            if u["role"] == "admin" and not active and self._active_admin_count() <= 1:
                raise ValueError("Son aktif admin pasifleştirilemez")
            sets.append("active=?"); args.append(1 if active else 0)
            if not active:
                sets.append("session_version=session_version+1")
        if not sets:
            return u
        with self._conn() as c:
            c.execute(f"UPDATE users SET {', '.join(sets)} WHERE id=?", (*args, user_id))
            if active is False:
                c.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (user_id,))
        self._user_cache.pop(user_id, None)
        return self.get_user(user_id)

    def _active_admin_count(self) -> int:
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1").fetchone()[0]

    def set_password(self, user_id: int, new_password: str) -> None:
        if len(new_password or "") < 10:
            raise ValueError("Şifre en az 10 karakter olmalı")
        with self._conn() as c:
            c.execute("UPDATE users SET pw_hash=?, session_version=session_version+1, failed_count=0, locked_until=NULL "
                      "WHERE id=?", (hash_password(new_password), user_id))
            c.execute("UPDATE sessions SET revoked=1 WHERE user_id=?", (user_id,))
        self._user_cache.pop(user_id, None)

    def delete_user(self, user_id: int) -> bool:
        u = self.get_user(user_id)
        if not u:
            return False
        if u["role"] == "admin" and u["active"] and self._active_admin_count() <= 1:
            raise ValueError("Son aktif admin silinemez")
        with self._conn() as c:
            c.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
            c.execute("DELETE FROM users WHERE id=?", (user_id,))
        self._user_cache.pop(user_id, None)
        return True

    # ---------- giriş ----------
    def authenticate(self, username: str, password: str, client: Dict[str, Any]) -> tuple:
        """(user_public | None, hata_kodu). Başarı ve başarısızlık login_events'e yazılır."""
        row = self.find_by_username(username)
        reason = None
        if row is None:
            verify_password(password or "", "scrypt$16384$8$1$AAAAAAAAAAAAAAAAAAAAAA$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
            reason = "UNKNOWN_USER"
        elif not row["active"]:
            reason = "DISABLED"
        elif row["locked_until"] and datetime.fromisoformat(row["locked_until"]) > _now():
            reason = "LOCKED"
        elif not verify_password(password or "", row["pw_hash"]):
            reason = "BAD_PASSWORD"
        uid = row["id"] if row is not None else None
        with self._conn() as c:
            if reason == "BAD_PASSWORD" and row is not None:
                fails = row["failed_count"] + 1
                lock = _iso(_now() + timedelta(minutes=LOCK_MINUTES)) if fails >= LOCK_AFTER_FAILS else None
                c.execute("UPDATE users SET failed_count=?, locked_until=? WHERE id=?",
                          (0 if lock else fails, lock, uid))
            elif reason is None:
                c.execute("UPDATE users SET failed_count=0, locked_until=NULL, last_login=? WHERE id=?", (_iso(), uid))
            c.execute(
                "INSERT INTO login_events (ts, username_tried, user_id, success, reason, ip, user_agent, device, os, browser, country, city) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (_iso(), (username or "")[:64], uid, 1 if reason is None else 0, reason, client.get("ip"),
                 (client.get("user_agent") or "")[:300], client.get("device"), client.get("os"), client.get("browser"),
                 client.get("country"), client.get("city")))
        if reason:
            return None, reason
        fresh = self.find_by_username(username)
        return (self._public(fresh), None) if fresh is not None else (None, "UNKNOWN_USER")

    def create_session(self, user_id: int, client: Dict[str, Any]) -> str:
        sid = secrets.token_urlsafe(18)
        with self._conn() as c:
            c.execute(
                "INSERT INTO sessions (id, user_id, created_at, last_seen, ip, user_agent, device, os, browser, country, city) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (sid, user_id, _iso(), _iso(), client.get("ip"), (client.get("user_agent") or "")[:300],
                 client.get("device"), client.get("os"), client.get("browser"), client.get("country"), client.get("city")))
        return sid

    def revoke_session(self, sid: str, user_id: Optional[int] = None) -> bool:
        with self._conn() as c:
            if user_id is None:
                cur = c.execute("UPDATE sessions SET revoked=1 WHERE id=?", (sid,))
            else:
                cur = c.execute("UPDATE sessions SET revoked=1 WHERE id=? AND user_id=?", (sid, user_id))
        self._user_cache.clear()
        return cur.rowcount > 0

    def revoke_all_sessions(self, user_id: int, except_sid: Optional[str] = None) -> int:
        with self._conn() as c:
            cur = c.execute("UPDATE sessions SET revoked=1 WHERE user_id=? AND id<>?", (user_id, except_sid or ""))
        self._user_cache.clear()
        return cur.rowcount

    def list_sessions(self, user_id: int, active_only: bool = True) -> List[Dict[str, Any]]:
        q = "SELECT id, created_at, last_seen, ip, device, os, browser, country, city, revoked FROM sessions WHERE user_id=?"
        if active_only:
            q += " AND revoked=0 AND last_seen>=?"
            args = (user_id, _iso(_now() - timedelta(hours=12)))
        else:
            args = (user_id,)
        with self._conn() as c:
            rows = [dict(r) for r in c.execute(q + " ORDER BY last_seen DESC LIMIT 50", args)]
        for r in rows:
            r["last_seen"] = self._pending_seen.get(r["id"], r["last_seen"])
        return rows

    def list_logins(self, user_id: Optional[int] = None, limit: int = 50) -> List[Dict[str, Any]]:
        q = "SELECT ts, username_tried, user_id, success, reason, ip, device, os, browser, country, city FROM login_events"
        args: tuple = ()
        if user_id is not None:
            q += " WHERE user_id=?"; args = (user_id,)
        with self._conn() as c:
            return [dict(r) for r in c.execute(q + " ORDER BY id DESC LIMIT ?", (*args, int(limit)))]

    def list_access(self, user_id: Optional[int] = None, limit: int = 50) -> List[Dict[str, Any]]:
        self.flush()
        q = "SELECT ts, user_id, event, path, status, ip FROM access_log"
        args: tuple = ()
        if user_id is not None:
            q += " WHERE user_id=?"; args = (user_id,)
        with self._conn() as c:
            return [dict(r) for r in c.execute(q + " ORDER BY id DESC LIMIT ?", (*args, int(limit)))]

    # ---------- istek başına doğrulama (RAM önbellekli) ----------
    def session_user(self, uid: int, sid: str, sv: int) -> Optional[Dict[str, Any]]:
        key = uid
        hit = self._user_cache.get(key)
        now = time.monotonic()
        if hit and now - hit[0] < USER_CACHE_TTL:
            user, revoked = hit[1], hit[2]
        else:
            with self._conn() as c:
                row = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
                revoked = {r["id"] for r in c.execute("SELECT id FROM sessions WHERE user_id=? AND revoked=1", (uid,))}
            user = self._public(row) if row else None
            self._user_cache[key] = (now, user, revoked)
        if not user or not user["active"] or user["session_version"] != sv or sid in revoked:
            return None
        self._pending_seen[sid] = _iso()
        return user

    def log_access(self, user_id: Optional[int], event: str, path: str, status: int, ip: Optional[str]) -> None:
        with self._lock:
            self._pending_access.append((_iso(), user_id, event, path[:200], status, ip))
            if len(self._pending_access) > 5000:
                self._pending_access = self._pending_access[-5000:]

    def flush(self) -> None:
        """Dakikalık döngüden çağrılır: RAM kuyruklarını toplu yazar."""
        with self._lock:
            acc, self._pending_access = self._pending_access, []
            seen, self._pending_seen = self._pending_seen, {}
        if not acc and not seen:
            return
        with self._conn() as c:
            if acc:
                c.executemany("INSERT INTO access_log (ts, user_id, event, path, status, ip) VALUES (?,?,?,?,?,?)", acc)
            if seen:
                c.executemany("UPDATE sessions SET last_seen=? WHERE id=?", [(v, k) for k, v in seen.items()])

    # ---------- link ile erişim (tek satır) ----------
    def get_share(self) -> Optional[Dict[str, Any]]:
        with self._conn() as c:
            row = c.execute("SELECT token, expires_at, pages, created_by, created_at FROM share_link WHERE id=1").fetchone()
        if not row:
            return None
        d = dict(row)
        d["pages"] = normalize_pages(json.loads(d.get("pages") or "[]"))
        return d

    def set_share(self, token: str, expires_at: int, pages: List[str], created_by: Optional[int]) -> None:
        with self._conn() as c:
            c.execute("INSERT INTO share_link (id, token, expires_at, pages, created_by, created_at) VALUES (1,?,?,?,?,?) "
                      "ON CONFLICT(id) DO UPDATE SET token=excluded.token, expires_at=excluded.expires_at, "
                      "pages=excluded.pages, created_by=excluded.created_by, created_at=excluded.created_at",
                      (token, int(expires_at), json.dumps(normalize_pages(pages)), created_by, _iso()))

    def clear_share(self) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM share_link WHERE id=1")

    def prune(self) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM login_events WHERE ts<?", (_iso(_now() - timedelta(days=RETENTION_LOGIN_DAYS)),))
            c.execute("DELETE FROM sessions WHERE last_seen<?", (_iso(_now() - timedelta(days=RETENTION_LOGIN_DAYS)),))
            c.execute("DELETE FROM access_log WHERE ts<?", (_iso(_now() - timedelta(days=RETENTION_ACCESS_DAYS)),))


_STORE: Optional[UserStore] = None


def get_store() -> UserStore:
    global _STORE
    if _STORE is None or _STORE.path != default_db_path():
        _STORE = UserStore()
    return _STORE
