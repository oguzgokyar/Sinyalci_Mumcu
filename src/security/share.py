"""Link ile erişim: admin'in açtığı 24 saatlik, 8 karakterli paylaşım anahtarı.

Adreste `?t=<anahtar>` ile gelen (ya da ilk ziyarette yazılan `sinyalci_share` çerezini taşıyan) oturumsuz
ziyaretçi, sanal bir SALT OKUNUR uzman olarak işlenir (yazmalar mevcut `permissions.allowed` kuralıyla 403).
Tek satırlık `share_link` tablosu (data/auth.db); istek başına yalnız RAM önbelleği okunur (5 sn).
"""
from __future__ import annotations

import hmac
import secrets
import time
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs

from src.security import permissions as perm

COOKIE = "sinyalci_share"
TTL_SEC = 24 * 3600
TOKEN_LEN = 8
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"   # karışan karakterler yok
CACHE_TTL = 5.0
# Varsayılan görünür sayfalar: Notlar hariç hepsi (Ayarlar hiçbir zaman — uzman kuralı)
DEFAULT_PAGES = [p for p in perm.PAGES if p != "notes"]
SHARE_USER_ID = -1

_cache: Dict[str, Any] = {"at": 0.0, "row": None}


def invalidate() -> None:
    _cache["at"] = 0.0
    _cache["row"] = None


def _store():
    from src.security.users import get_store
    return get_store()


def _row() -> Optional[Dict[str, Any]]:
    now = time.monotonic()
    if _cache["at"] and now - _cache["at"] < CACHE_TTL:
        return _cache["row"]
    row = _store().get_share()
    _cache["row"], _cache["at"] = row, now
    return row


def _active(row: Optional[Dict[str, Any]]) -> bool:
    return bool(row and row.get("token") and int(row.get("expires_at") or 0) > int(time.time()))


def status() -> Dict[str, Any]:
    row = _row()
    if not _active(row):
        return {"active": False, "token": None, "expires_at": None, "expires_in_sec": 0,
                "pages": DEFAULT_PAGES, "page_catalog": [{"key": k, **v} for k, v in perm.PAGES.items()]}
    assert row is not None
    exp = int(row["expires_at"])
    return {"active": True, "token": row["token"], "expires_in_sec": max(0, exp - int(time.time())),
            "expires_at": datetime.fromtimestamp(exp, timezone.utc).isoformat(timespec="seconds"),
            "pages": row["pages"], "page_catalog": [{"key": k, **v} for k, v in perm.PAGES.items()]}


def enable(pages: Optional[List[str]], by_user_id: Optional[int]) -> Dict[str, Any]:
    """Her etkinleştirme YENİ anahtar üretir (eski linkler ölür)."""
    pg = perm.normalize_pages(pages if pages is not None else DEFAULT_PAGES)
    if not pg:
        raise ValueError("En az bir sayfa seçin.")
    token = "".join(secrets.choice(_ALPHABET) for _ in range(TOKEN_LEN))
    _store().set_share(token, int(time.time()) + TTL_SEC, pg, by_user_id)
    invalidate()
    return status()


def disable() -> None:
    _store().clear_share()
    invalidate()


def _query_token(scope) -> Optional[str]:
    qs = (scope.get("query_string") or b"").decode("latin-1")
    if "t=" not in qs:
        return None
    vals = parse_qs(qs).get("t")
    return vals[0] if vals else None


def _cookie_token(headers: Dict[str, str]) -> Optional[str]:
    raw = headers.get("cookie")
    if not raw:
        return None
    try:
        c = SimpleCookie()
        c.load(raw)
        m = c.get(COOKIE)
        return m.value if m else None
    except Exception:
        return None


def resolve(scope, headers: Dict[str, str]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """(sanal kullanıcı | None, yazılacak çerez değeri | None). Oturumsuz istekler için çağrılır."""
    q, ck = _query_token(scope), _cookie_token(headers)
    if not q and not ck:
        return None, None
    row = _row()
    if not _active(row):
        return None, None
    assert row is not None
    token = str(row["token"])
    via_query = bool(q) and hmac.compare_digest(str(q).encode(), token.encode())
    via_cookie = bool(ck) and hmac.compare_digest(str(ck).encode(), token.encode())
    if not (via_query or via_cookie):
        return None, None
    user = {"id": SHARE_USER_ID, "username": "paylasim", "display_name": "Paylaşılan görünüm",
            "role": "expert", "pages": list(row["pages"]), "sid": None, "shared": True, "active": True}
    set_cookie = token if via_query and not via_cookie else None
    return user, set_cookie


def cookie_header(token: Optional[str], secure: bool) -> bytes:
    """Set-Cookie başlığı. token=None → çerezi sil."""
    if token is None:
        return f"{COOKIE}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax".encode()
    row = _row() or {}
    max_age = max(60, int(row.get("expires_at") or 0) - int(time.time()))
    return (f"{COOKIE}={token}; Max-Age={max_age}; Path=/; HttpOnly; SameSite=Lax"
            + ("; Secure" if secure else "")).encode()
