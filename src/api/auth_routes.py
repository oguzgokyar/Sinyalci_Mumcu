"""Giriş / çıkış / profil (/api/v1/me) ve admin kullanıcı yönetimi (/api/v1/admin/*)."""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from src.security import permissions as perm
from src.security.auth import COOKIE_NAME, SESSION_TTL_SEC, auth_enabled, generate_password, read_session, sign_session
from src.security.client_info import client_info
from src.security.users import get_store

auth_router = APIRouter(tags=["auth"])

_ANON_ADMIN = {"id": 0, "username": "local", "display_name": "Yerel (giriş kapalı)", "role": "admin",
               "pages": list(perm.PAGES), "sid": None}


class LoginBody(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=256)


class PasswordBody(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., min_length=10, max_length=256)


class NewUserBody(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    display_name: str = Field("", max_length=80)
    pages: List[str] = Field(default_factory=list)
    password: Optional[str] = Field(None, min_length=10, max_length=256)


class UpdateUserBody(BaseModel):
    pages: Optional[List[str]] = None
    active: Optional[bool] = None
    display_name: Optional[str] = Field(None, max_length=80)


def current_user(request: Request) -> Dict[str, Any]:
    u = (request.scope.get("state") or {}).get("user")
    if u:
        return u
    if not auth_enabled():
        return _ANON_ADMIN
    raise HTTPException(status_code=401, detail="Oturum gerekli.")


def _require_admin(request: Request) -> Dict[str, Any]:
    u = current_user(request)
    if u.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Yalnız admin.")
    return u


def _client(request: Request) -> Dict[str, Any]:
    peer = request.client.host if request.client else None
    return client_info(peer, {k.lower(): v for k, v in request.headers.items()})


def _secure_cookie(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    return proto == "https" or os.environ.get("SINYALCI_COOKIE_SECURE", "").lower() in ("1", "true")


# ---------------- sayfa + giriş ----------------
@auth_router.get("/login", include_in_schema=False)
def login_page():
    return FileResponse("ui/auth/login.html", headers={"cache-control": "no-store"})


@auth_router.post("/api/v1/auth/login")
def login(body: LoginBody, request: Request):
    store = get_store()
    info = _client(request)
    user, err = store.authenticate(body.username, body.password, info)
    if err:
        msg = {"LOCKED": "Çok fazla hatalı deneme. 10 dakika sonra tekrar deneyin.",
               "DISABLED": "Hesap pasif. Yöneticinize başvurun."}.get(err, "Kullanıcı adı veya şifre hatalı.")
        return JSONResponse({"detail": msg, "code": "LOGIN_FAILED"}, status_code=401)
    assert user is not None
    sid = store.create_session(user["id"], info)
    token = sign_session({"uid": user["id"], "sid": sid, "sv": user["session_version"]})
    store.log_access(user["id"], "LOGIN", "/login", 200, info.get("ip"))
    resp = JSONResponse({"status": "ok", "user": _me_payload(user)})
    resp.set_cookie(COOKIE_NAME, token, max_age=SESSION_TTL_SEC, httponly=True, samesite="strict",
                    secure=_secure_cookie(request), path="/")
    return resp


@auth_router.post("/api/v1/auth/logout")
def logout(request: Request):
    u = (request.scope.get("state") or {}).get("user")
    if u and u.get("sid"):
        get_store().revoke_session(u["sid"], u["id"])
    resp = JSONResponse({"status": "ok"})
    resp.delete_cookie(COOKIE_NAME, path="/")
    return resp


@auth_router.get("/logout", include_in_schema=False)
def logout_get(request: Request):
    logout(request)
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(COOKIE_NAME, path="/")
    return resp


# ---------------- kendi hesabım ----------------
def _me_payload(u: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": u["id"], "username": u["username"], "display_name": u.get("display_name") or u["username"],
        "role": u["role"], "pages": list(perm.PAGES) if u["role"] == "admin" else (u.get("pages") or []),
        "auth_enabled": auth_enabled(),
    }


@auth_router.get("/api/v1/me")
def me(request: Request):
    u = current_user(request)
    out = _me_payload(u)
    out["page_catalog"] = [{"key": k, **v} for k, v in perm.PAGES.items()]
    out["session_id"] = u.get("sid")
    return out


@auth_router.get("/api/v1/me/security")
def my_security(request: Request):
    u = current_user(request)
    if not u.get("id"):
        return {"sessions": [], "logins": [], "show_logins": False}
    store = get_store()
    sessions = store.list_sessions(u["id"])
    for s in sessions:
        s["current"] = s["id"] == u.get("sid")
    # Uzman yalnız aktif oturumlarını görür; giriş geçmişi (IP/konum dökümü) yalnız admin'e döner.
    is_admin = u.get("role") == "admin"
    return {"sessions": sessions,
            "logins": store.list_logins(u["id"], limit=20) if is_admin else [],
            "show_logins": is_admin}


@auth_router.post("/api/v1/me/password")
def change_my_password(body: PasswordBody, request: Request):
    u = current_user(request)
    if not u.get("id"):
        raise HTTPException(status_code=400, detail="Giriş sistemi kapalı.")
    store = get_store()
    row = store.find_by_username(u["username"])
    from src.security.auth import verify_password
    if row is None or not verify_password(body.current_password, row["pw_hash"]):
        raise HTTPException(status_code=400, detail="Mevcut şifre hatalı.")
    store.set_password(u["id"], body.new_password)
    resp = JSONResponse({"status": "ok", "detail": "Şifre değişti; tüm oturumlar kapatıldı, yeniden giriş yapın."})
    resp.delete_cookie(COOKIE_NAME, path="/")
    return resp


@auth_router.post("/api/v1/me/sessions/{sid}/revoke")
def revoke_my_session(sid: str, request: Request):
    u = current_user(request)
    if not get_store().revoke_session(sid, u["id"]):
        raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
    return {"status": "ok"}


# ---------------- admin ----------------
@auth_router.get("/api/v1/admin/users")
def admin_list_users(request: Request):
    _require_admin(request)
    return {"users": get_store().list_users(),
            "page_catalog": [{"key": k, **v} for k, v in perm.PAGES.items()]}


@auth_router.post("/api/v1/admin/users")
def admin_create_user(request: Request, body: NewUserBody):
    _require_admin(request)
    pw = body.password or generate_password()
    try:
        user = get_store().create_user(body.username, pw, role="expert", display_name=body.display_name,
                                       pages=body.pages)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        if "UNIQUE" in str(e):
            raise HTTPException(status_code=409, detail="Bu kullanıcı adı zaten var.")
        raise
    # Geçici şifre yalnız bu yanıtta bir kez döner (saklanmaz)
    return {"user": user, "temporary_password": None if body.password else pw}


@auth_router.put("/api/v1/admin/users/{user_id}")
def admin_update_user(user_id: int, request: Request, body: UpdateUserBody):
    me_ = _require_admin(request)
    if body.active is False and user_id == me_.get("id"):
        raise HTTPException(status_code=422, detail="Kendi hesabınızı pasifleştiremezsiniz.")
    try:
        u = get_store().update_user(user_id, pages=body.pages, active=body.active, display_name=body.display_name)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if u is None:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")
    return {"user": u}


@auth_router.post("/api/v1/admin/users/{user_id}/reset-password")
def admin_reset_password(user_id: int, request: Request):
    _require_admin(request)
    store = get_store()
    if store.get_user(user_id) is None:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")
    pw = generate_password()
    store.set_password(user_id, pw)
    return {"status": "ok", "temporary_password": pw}


@auth_router.post("/api/v1/admin/users/{user_id}/revoke-sessions")
def admin_revoke_sessions(user_id: int, request: Request):
    me_ = _require_admin(request)
    n = get_store().revoke_all_sessions(user_id, except_sid=me_.get("sid") if user_id == me_.get("id") else None)
    return {"status": "ok", "revoked": n}


# ---------------- yapay zekâ araçları için erişim linki ----------------
# Mevcut uzman hesabı (salt okunur, seçili sayfalar) için süreli oturum jetonu üretir. Yeni rol/tablo yok:
# jeton = normal giriş jetonu; kapatma = mevcut "Oturumları kapat" / "Pasifleştir".
@auth_router.post("/api/v1/admin/users/{user_id}/access-link")
def admin_access_link(user_id: int, request: Request, hours: int = Query(24, ge=1, le=168)):
    _require_admin(request)
    store = get_store()
    user = store.get_user(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")
    if user["role"] != "expert":
        raise HTTPException(status_code=422, detail="Erişim linki yalnız uzman (salt okunur) hesaplar için üretilir.")
    if not user["active"]:
        raise HTTPException(status_code=422, detail="Hesap pasif; önce etkinleştirin.")
    info = _client(request)
    info["user_agent"] = "Erişim linki (" + str(hours) + " sa)"
    sid = store.create_session(user_id, info)
    ttl = hours * 3600
    import time as _time
    from datetime import datetime, timezone
    exp = int(_time.time()) + ttl
    token = sign_session({"uid": user_id, "sid": sid, "sv": user["session_version"], "exp": exp, "lnk": 1})
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or "localhost"
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    store.log_access(None, "ACCESS_LINK", f"user:{user_id} {hours}h", 200, info.get("ip"))
    return {"url": f"{proto}://{host}/l/{token}", "hours": hours,
            "expires_at": datetime.fromtimestamp(exp, timezone.utc).isoformat(timespec="seconds")}


@auth_router.get("/l/{token}", include_in_schema=False)
def open_access_link(token: str, request: Request):
    data = read_session(token)
    user = None
    if data and data.get("lnk"):
        try:
            user = get_store().session_user(int(data["uid"]), str(data["sid"]), int(data["sv"]))
        except Exception:
            user = None
    if not data or not user or user.get("role") != "expert":
        return RedirectResponse("/login", status_code=303, headers={"cache-control": "no-store"})
    import time as _time
    max_age = max(60, int(data["exp"]) - int(_time.time()))
    # SameSite=Lax: başka uygulamadan tıklanan linkte çerez ilk istekle birlikte gitsin.
    # Yönlendirme HTML ile (aynı site gezinmesi) yapılır; jeton adres geçmişinde kalmaz.
    html = ('<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex">'
            '<title>Sinyalci</title><script>var h=location.hash;'
            'location.replace("/"+(/^#\\/[A-Za-z0-9_\\-\\/?=&.%]{0,200}$/.test(h)?h:""))</script><a href="/">Devam</a>')
    resp = HTMLResponse(html, headers={"cache-control": "no-store", "x-robots-tag": "noindex, nofollow",
                                       "referrer-policy": "no-referrer"})
    resp.set_cookie(COOKIE_NAME, token, max_age=max_age, httponly=True, samesite="lax",
                    secure=_secure_cookie(request), path="/")
    get_store().log_access(user["id"], "LINK_OPEN", "/l", 200, _client(request).get("ip"))
    return resp


@auth_router.post("/api/v1/admin/sessions/{sid}/revoke")
def admin_revoke_one(sid: str, request: Request):
    _require_admin(request)
    if not get_store().revoke_session(sid):
        raise HTTPException(status_code=404, detail="Oturum bulunamadı.")
    return {"status": "ok"}


@auth_router.delete("/api/v1/admin/users/{user_id}")
def admin_delete_user(user_id: int, request: Request):
    me_ = _require_admin(request)
    if user_id == me_.get("id"):
        raise HTTPException(status_code=422, detail="Kendi hesabınızı silemezsiniz.")
    try:
        ok = get_store().delete_user(user_id)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if not ok:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")
    return {"status": "ok"}


@auth_router.get("/api/v1/admin/users/{user_id}/activity")
def admin_user_activity(user_id: int, request: Request):
    _require_admin(request)
    store = get_store()
    return {"sessions": store.list_sessions(user_id), "logins": store.list_logins(user_id),
            "access": store.list_access(user_id)}


@auth_router.get("/api/v1/admin/logins")
def admin_recent_logins(request: Request, limit: int = 100):
    _require_admin(request)
    return {"logins": get_store().list_logins(None, limit=min(max(limit, 1), 500))}


@auth_router.post("/api/v1/me/page-open")
def page_open(request: Request, page: str = Body(..., embed=True)):
    """Sekme açılışı erişim kaydına tek olay olarak yazılır (yoklamalar kaydedilmez)."""
    u = current_user(request)
    if u.get("id"):
        get_store().log_access(u["id"], "PAGE_OPEN", str(page)[:40], 200, _client(request).get("ip"))
    return {"status": "ok"}
