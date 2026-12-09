"""Link ile erişim: 24 saatlik 8 karakterli paylaşım anahtarı (?t=) → salt okunur ziyaretçi."""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from src.security import permissions as perm

ADMIN_PW = "AdminSifre12345"
EXPERT_PW = "UzmanSifre12345"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_AUTH_MODE", "on")
    monkeypatch.setenv("SINYALCI_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("SINYALCI_SESSION_SECRET", "t" * 64)
    import src.security.users as users_mod
    monkeypatch.setattr(users_mod, "_STORE", None)
    import src.security.gate as gate_mod
    gate_mod._rate.clear()
    from src.security import share
    share.invalidate()
    store = users_mod.get_store()
    store.create_user("admin", ADMIN_PW, role="admin")
    store.create_user("uzman1", EXPERT_PW, role="expert", pages=["cockpit"])
    from src.api.main import create_app
    app = create_app()
    admin = TestClient(app)
    assert admin.post("/api/v1/auth/login", json={"username": "admin", "password": ADMIN_PW}).status_code == 200
    return app, admin, store, share


def _enable(admin, pages=None):
    r = admin.post("/api/v1/admin/share", json={"pages": pages} if pages is not None else {})
    assert r.status_code == 200, r.text
    return r.json()


def test_enable_creates_8char_token_24h(env):
    app, admin, *_ = env
    assert admin.get("/api/v1/admin/share").json()["active"] is False
    s = _enable(admin)
    assert s["active"] is True and len(s["token"]) == 8 and s["token"].isalnum()
    left = s["expires_in_sec"]
    assert 24 * 3600 - 60 < left <= 24 * 3600
    assert "notes" not in s["pages"] and "cockpit" in s["pages"] and "btlab" in s["pages"]
    assert admin.get("/api/v1/me").json()["share"]["token"] == s["token"]


def test_query_token_grants_read_only_and_sets_cookie(env):
    app, admin, *_ = env
    tok = _enable(admin)["token"]
    v = TestClient(app)
    r = v.get(f"/?t={tok}", follow_redirects=False)
    assert r.status_code == 200 and "<html" in r.text.lower()
    sc = r.headers["set-cookie"].lower()
    assert "sinyalci_share=" in sc and "httponly" in sc and "samesite=lax" in sc
    assert "noindex" in r.headers.get("x-robots-tag", "")
    # sonraki istekler ?t= olmadan çerezle
    me = v.get("/api/v1/me").json()
    assert me["role"] == "expert" and me.get("shared") is True and "share" not in me
    assert v.get("/static/router.js").status_code == 200
    assert v.get("/api/v1/bt/runs").status_code != 401


def test_writes_forbidden_for_share_visitor(env):
    app, admin, *_ = env
    tok = _enable(admin)["token"]
    v = TestClient(app)
    v.get(f"/?t={tok}")
    for m, p in (("post", "/api/v1/positions/close-all"), ("post", "/api/v1/control/panic_close"),
                 ("post", "/api/v1/admin/share"), ("delete", "/api/v1/admin/share"),
                 ("post", "/api/v1/me/password"), ("post", "/api/v1/me/page-open")):
        assert getattr(v, m)(p).status_code in (403, 422), (m, p)
    assert v.get("/api/v1/settings").status_code == 403
    assert v.get("/api/v1/admin/share").status_code == 403


def test_pages_respected(env):
    app, admin, *_ = env
    tok = _enable(admin, pages=["cockpit"])["token"]
    v = TestClient(app)
    v.get(f"/?t={tok}")
    assert v.get("/api/v1/market/state?symbol=EURUSD").status_code != 403
    assert v.get("/api/v1/bt/runs").status_code == 403
    assert v.get("/api/v1/notes").status_code == 403


def test_bad_token_and_no_token_go_to_login(env):
    app, admin, *_ = env
    _enable(admin)
    v = TestClient(app)
    r = v.get("/?t=YANLIS12", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert "set-cookie" not in r.headers
    assert v.get("/api/v1/me").status_code == 401
    assert v.get("/?t=", follow_redirects=False).status_code == 303


def test_expired_token_goes_to_login(env, monkeypatch):
    app, admin, store, share = env
    tok = _enable(admin)["token"]
    v = TestClient(app)
    assert v.get(f"/?t={tok}", follow_redirects=False).status_code == 200
    real = time.time
    monkeypatch.setattr(share.time, "time", lambda: real() + 24 * 3600 + 5)
    share.invalidate()
    assert v.get("/", follow_redirects=False).status_code == 303
    assert v.get("/api/v1/me").status_code == 401
    assert TestClient(app).get(f"/?t={tok}", follow_redirects=False).status_code == 303
    monkeypatch.setattr(share.time, "time", real)
    assert admin.get("/api/v1/admin/share").json()["active"] is True   # gerçek saatle hâlâ geçerli


def test_disable_kills_cookie_and_query_immediately(env):
    app, admin, *_ = env
    tok = _enable(admin)["token"]
    v = TestClient(app)
    v.get(f"/?t={tok}")
    assert v.get("/api/v1/me").status_code == 200
    assert admin.delete("/api/v1/admin/share").status_code == 200
    assert v.get("/api/v1/me").status_code == 401
    assert TestClient(app).get(f"/?t={tok}", follow_redirects=False).status_code == 303
    assert admin.get("/api/v1/me").json().get("share") is None


def test_reenable_new_token_old_dead(env):
    app, admin, *_ = env
    old = _enable(admin)["token"]
    v = TestClient(app)
    v.get(f"/?t={old}")
    admin.delete("/api/v1/admin/share")
    new = _enable(admin)["token"]
    assert new != old
    assert v.get("/api/v1/me").status_code == 401                   # eski çerez ölü
    assert TestClient(app).get(f"/?t={old}", follow_redirects=False).status_code == 303
    assert TestClient(app).get(f"/?t={new}", follow_redirects=False).status_code == 200


def test_admin_session_not_downgraded_by_t(env):
    app, admin, *_ = env
    tok = _enable(admin)["token"]
    r = admin.get(f"/?t={tok}", follow_redirects=False)
    assert r.status_code == 200 and "sinyalci_share" not in r.headers.get("set-cookie", "")
    assert admin.get("/api/v1/me").json()["role"] == "admin"
    assert admin.get("/api/v1/settings").status_code == 200


def test_expert_cannot_enable_and_me_hides_share(env):
    app, admin, *_ = env
    _enable(admin)
    ex = TestClient(app)
    ex.post("/api/v1/auth/login", json={"username": "uzman1", "password": EXPERT_PW})
    assert ex.post("/api/v1/admin/share", json={}).status_code == 403
    assert ex.get("/api/v1/admin/share").status_code == 403
    assert "share" not in ex.get("/api/v1/me").json()


def test_share_rate_limit_is_per_ip(env, monkeypatch):
    app, admin, *_ = env
    tok = _enable(admin)["token"]
    import src.security.gate as gate_mod
    monkeypatch.setattr(gate_mod, "EXPERT_RATE_PER_MIN", 3)
    a = TestClient(app)
    a.get(f"/?t={tok}")
    codes = [a.get("/api/v1/me").status_code for _ in range(5)]
    assert 429 in codes
    gate_mod._rate.clear()
    b = TestClient(app, client=("10.9.9.9", 50000))
    b.get(f"/?t={tok}")
    assert b.get("/api/v1/me").status_code == 200


def test_websocket_accepts_share_cookie(env):
    app, admin, *_ = env
    tok = _enable(admin)["token"]
    v = TestClient(app)
    v.get(f"/?t={tok}")
    with v.websocket_connect("/ws") as ws:
        assert ws is not None


def test_old_access_link_route_removed(env):
    app, admin, *_ = env
    assert not perm.is_public("/l/abc")
    assert admin.post("/api/v1/admin/users/2/access-link").status_code in (404, 405)
    r = TestClient(app).get("/l/abc.def", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_logout_clears_share_cookie(env):
    app, admin, *_ = env
    r = admin.post("/api/v1/auth/logout")
    assert "sinyalci_share=" in r.headers.get("set-cookie", "")
