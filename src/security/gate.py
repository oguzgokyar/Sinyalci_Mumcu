"""Erişim kapısı (saf ASGI, BaseHTTPMiddleware değil): HTTP ve WebSocket için varsayılan kapalı.

İstek başına: 1 HMAC doğrulama + RAM önbellekten kullanıcı (5 sn). Yazma yok; kayıtlar kuyruğa alınır.
"""
from __future__ import annotations

import json
import time
from collections import defaultdict, deque
from http.cookies import SimpleCookie
from typing import Any, Deque, Dict, Optional

from src.security import permissions as perm
from src.security.auth import COOKIE_NAME, auth_enabled, read_session
from src.security.client_info import client_ip

EXPERT_RATE_PER_MIN = 240
_rate: Dict[Any, Deque[float]] = defaultdict(deque)


def _headers(scope) -> Dict[str, str]:
    return {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers") or []}


def _cookie(headers: Dict[str, str]) -> Optional[str]:
    raw = headers.get("cookie")
    if not raw:
        return None
    try:
        c = SimpleCookie()
        c.load(raw)
        m = c.get(COOKIE_NAME)
        return m.value if m else None
    except Exception:
        return None


def resolve_user(scope) -> Optional[Dict[str, Any]]:
    """Çerezdeki oturumdan aktif kullanıcıyı çözer (yoksa None)."""
    from src.security.users import get_store
    data = read_session(_cookie(_headers(scope)))
    if not data:
        return None
    try:
        user = get_store().session_user(int(data["uid"]), str(data["sid"]), int(data["sv"]))
    except Exception:
        return None
    if user:
        user = dict(user, sid=data["sid"])
    return user


def _rate_ok(uid: Any) -> bool:
    now = time.monotonic()
    q = _rate[uid]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= EXPERT_RATE_PER_MIN:
        return False
    q.append(now)
    return True


async def _send_json(send, status: int, body: Dict[str, Any]) -> None:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json; charset=utf-8"),
                            (b"cache-control", b"no-store"), (b"content-length", str(len(data)).encode())]})
    await send({"type": "http.response.body", "body": data})


async def _redirect(send, location: str) -> None:
    await send({"type": "http.response.start", "status": 303,
                "headers": [(b"location", location.encode()), (b"cache-control", b"no-store"),
                            (b"content-length", b"0")]})
    await send({"type": "http.response.body", "body": b""})


class AuthGate:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket") or not auth_enabled():
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        if scope["type"] == "http" and perm.is_public(path):
            return await self.app(scope, receive, send)

        user = resolve_user(scope)
        from src.security.users import get_store
        store = get_store()
        peer = (scope.get("client") or (None,))[0]
        share_cookie: Optional[str] = None
        if not user:
            # Link ile erişim: ?t=<anahtar> veya sinyalci_share çerezi → sanal salt okunur uzman
            from src.security import share
            hdrs = _headers(scope)
            user, share_cookie = share.resolve(scope, hdrs)
            if user and share_cookie and scope["type"] == "http":
                store.log_access(None, "SHARE_OPEN", path[:120], 200, client_ip(peer, hdrs))

        if scope["type"] == "websocket":
            if not user:
                await send({"type": "websocket.close", "code": 4401})
                return
            ws_state: Dict[str, Any] = scope.setdefault("state", {})
            ws_state["user"] = user
            return await self.app(scope, receive, send)

        method = scope.get("method", "GET")
        if not user:
            if path.startswith("/api/"):
                return await _send_json(send, 401, {"detail": "Oturum gerekli.", "code": "AUTH_REQUIRED"})
            return await _redirect(send, "/login")

        role, pages = user["role"], user.get("pages") or []
        if not perm.allowed(role, pages, method, path):
            store.log_access(None if user.get("shared") else user["id"], "DENIED", f"{method} {path}", 403,
                             client_ip(peer, _headers(scope)))
            return await _send_json(send, 403, {"detail": "Bu işlem için yetkiniz yok.", "code": "FORBIDDEN"})
        rate_key = f"share:{client_ip(peer, _headers(scope))}" if user.get("shared") else user["id"]
        if role != "admin" and path.startswith("/api/") and not _rate_ok(rate_key):
            store.log_access(None if user.get("shared") else user["id"], "RATE_LIMIT", f"{method} {path}", 429,
                             client_ip(peer, _headers(scope)))
            return await _send_json(send, 429, {"detail": "Çok fazla istek; biraz bekleyin.", "code": "RATE_LIMIT"})
        if role != "admin":
            q: bytes = scope.get("query_string") or b""
            nq = perm.strip_heavy_query(role, path, q)
            if nq != q:
                scope = dict(scope)
                scope["query_string"] = nq
        state: Dict[str, Any] = scope.setdefault("state", {})
        state["user"] = user
        if user.get("shared"):
            return await self.app(scope, receive, _share_send(send, share_cookie, _is_https(scope)))
        return await self.app(scope, receive, send)


def _is_https(scope) -> bool:
    h = _headers(scope)
    return (h.get("x-forwarded-proto") or scope.get("scheme") or "") == "https"


def _share_send(send, cookie_token: Optional[str], secure: bool):
    """Paylaşım ziyaretçisi yanıtları: arama motoru dizinlemesin; ilk ziyarette çerezi yaz."""
    from src.security import share

    async def wrapped(message):
        if message.get("type") == "http.response.start":
            headers = list(message.get("headers") or [])
            headers.append((b"x-robots-tag", b"noindex, nofollow"))
            if cookie_token:
                headers.append((b"set-cookie", share.cookie_header(cookie_token, secure)))
            message = dict(message, headers=headers)
        await send(message)
    return wrapped
