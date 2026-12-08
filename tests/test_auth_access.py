"""Faz 1+2: giriş, oturum, kullanıcı deposu, istemci bilgisi, erişim kapısı ve WS olay süzgeci."""
from __future__ import annotations

import asyncio
import time

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from src.security import auth, permissions as perm
from src.security.client_info import client_ip, parse_user_agent, geo_lookup
from src.security.users import UserStore

ADMIN_PW = "AdminSifre12345"
EXPERT_PW = "UzmanSifre12345"


@pytest.fixture
def auth_env(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_AUTH_MODE", "on")
    monkeypatch.setenv("SINYALCI_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("SINYALCI_SESSION_SECRET", "t" * 64)
    import src.security.users as users_mod
    monkeypatch.setattr(users_mod, "_STORE", None)
    import src.security.gate as gate_mod
    gate_mod._rate.clear()
    store = users_mod.get_store()
    admin = store.create_user("admin", ADMIN_PW, role="admin", display_name="Admin")
    expert = store.create_user("uzman1", EXPERT_PW, role="expert", display_name="Uzman",
                               pages=["cockpit", "signals"])
    from src.api.main import create_app
    return TestClient(create_app()), store, admin, expert


def _login(client, username, password):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


# ---------------- çekirdek ----------------
def test_password_hash_roundtrip_and_salted():
    h1, h2 = auth.hash_password("abcdefghijk1"), auth.hash_password("abcdefghijk1")
    assert h1 != h2 and h1.startswith("scrypt$")
    assert auth.verify_password("abcdefghijk1", h1)
    assert not auth.verify_password("yanlis-sifre", h1)
    assert not auth.verify_password("x", "bozuk$deger")


def test_generated_password_is_strong():
    pw = auth.generate_password()
    assert len(pw) == 16
    assert any(c.isdigit() for c in pw) and any(c.isupper() for c in pw) and any(c.islower() for c in pw)
    assert not set(pw) & set("0O1lI")


def test_session_token_signature_and_expiry():
    secret = b"s" * 64
    tok = auth.sign_session({"uid": 1, "sid": "a", "sv": 1}, secret)
    data = auth.read_session(tok, secret)
    assert data is not None and data["uid"] == 1
    body, sig = tok.rsplit(".", 1)
    tampered = body[:-2] + ("AA" if body[-2:] != "AA" else "BB") + "." + sig
    assert auth.read_session(tampered, secret) is None
    assert auth.read_session(tok, b"x" * 64) is None
    old = auth.sign_session({"uid": 1, "sid": "a", "sv": 1, "exp": int(time.time()) - 5}, secret)
    assert auth.read_session(old, secret) is None


# ---------------- depo ----------------
def test_lockout_after_five_failures(tmp_path):
    st = UserStore(str(tmp_path / "a.db"))
    st.create_user("ali", "dogrusifre123", role="expert")
    cl = {"ip": "1.2.3.4"}
    for _ in range(5):
        assert st.authenticate("ali", "yanlis", cl) == (None, "BAD_PASSWORD")
    assert st.authenticate("ali", "dogrusifre123", cl)[1] == "LOCKED"
    logs = st.list_logins()
    assert len(logs) == 6 and logs[0]["reason"] == "LOCKED" and logs[0]["ip"] == "1.2.3.4"


def test_last_admin_cannot_be_disabled_or_deleted(tmp_path):
    st = UserStore(str(tmp_path / "a.db"))
    a = st.create_user("boss", "dogrusifre123", role="admin")
    with pytest.raises(ValueError):
        st.update_user(a["id"], active=False)
    with pytest.raises(ValueError):
        st.delete_user(a["id"])


def test_password_change_revokes_sessions(tmp_path):
    st = UserStore(str(tmp_path / "a.db"))
    u = st.create_user("veli", "dogrusifre123", role="expert")
    sid = st.create_session(u["id"], {})
    assert st.session_user(u["id"], sid, u["session_version"])
    st.set_password(u["id"], "yenisifre12345")
    assert st.session_user(u["id"], sid, u["session_version"]) is None


def test_unknown_pages_are_dropped(tmp_path):
    st = UserStore(str(tmp_path / "a.db"))
    u = st.create_user("ayse", "dogrusifre123", role="expert", pages=["cockpit", "settings", "hack"])
    assert u["pages"] == ["cockpit"]


def test_access_log_is_batched_not_written_per_request(tmp_path):
    st = UserStore(str(tmp_path / "a.db"))
    st.log_access(1, "DENIED", "GET /x", 403, "1.1.1.1")
    with st._conn() as c:
        assert c.execute("SELECT COUNT(*) FROM access_log").fetchone()[0] == 0
    st.flush()
    with st._conn() as c:
        assert c.execute("SELECT COUNT(*) FROM access_log").fetchone()[0] == 1


# ---------------- istemci bilgisi ----------------
def test_client_ip_trusts_forwarded_only_from_proxy():
    h = {"x-forwarded-for": "9.9.9.9, 85.100.1.2"}
    assert client_ip("10.0.1.5", h) == "85.100.1.2"          # Traefik arkasından gerçek IP
    assert client_ip("85.100.1.2", {"x-forwarded-for": "1.1.1.1"}) == "85.100.1.2"  # sahte başlık yok sayılır
    assert client_ip("10.0.1.5", {"x-real-ip": "77.1.1.1"}) == "77.1.1.1"


def test_user_agent_parsing():
    assert parse_user_agent("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Version/17 Mobile Safari/604.1") == \
        {"device": "Mobil", "os": "iOS", "browser": "Safari"}
    assert parse_user_agent("Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120 Safari/537.36 Edg/120") == \
        {"device": "Masaüstü", "os": "Windows", "browser": "Edge"}
    assert parse_user_agent("")["device"] == "Bilinmiyor"


def test_geo_lookup_without_db_is_safe():
    assert geo_lookup("85.100.1.2") == {"country": None, "city": None}
    assert geo_lookup("10.0.0.1")["country"] == "Yerel ağ"
    assert geo_lookup("bozuk") == {"country": None, "city": None}


# ---------------- izin kuralları ----------------
def test_expert_writes_are_always_denied_except_own_account():
    for path in ("/api/v1/positions/close-all", "/api/v1/autopilot/toggle", "/api/v1/settings",
                 "/api/v1/bt/base-run", "/api/v1/signals/1/execute", "/api/v1/admin/users"):
        assert not perm.allowed("expert", list(perm.PAGES), "POST", path)
        assert perm.allowed("admin", [], "POST", path)
    assert perm.allowed("expert", [], "POST", "/api/v1/me/password")
    assert perm.allowed("expert", [], "POST", "/api/v1/auth/logout")


def test_expert_reads_follow_page_map():
    assert perm.allowed("expert", ["strategy"], "GET", "/api/v1/strategy/pipeline")
    assert not perm.allowed("expert", ["cockpit"], "GET", "/api/v1/strategy/pipeline")
    assert not perm.allowed("expert", ["signals"], "GET", "/api/v1/signals-view/bt/runs")
    assert perm.allowed("expert", ["signals.backtest"], "GET", "/api/v1/signals-view/bt/runs")
    assert not perm.allowed("expert", list(perm.PAGES), "GET", "/api/v1/settings")
    assert not perm.allowed("expert", list(perm.PAGES), "GET", "/openapi.json")
    assert not perm.allowed("expert", list(perm.PAGES), "GET", "/api/v1/admin/users")
    assert perm.allowed("expert", [], "GET", "/api/v1/me")
    assert not perm.allowed("expert", [], "GET", "/api/v1/market/state")


def test_strategy_page_permission_does_not_open_settings_reads():
    assert perm.allowed("expert", ["strategy"], "GET", "/api/v1/strategy/pipeline")
    for p in ("/api/v1/operations/market-calendar", "/api/v1/signals/lifecycle",
              "/api/v1/signals/lifecycle/config", "/api/v1/operations/circuit-breaker"):
        assert not perm.allowed("expert", ["strategy"], "GET", p), p
    # İşlemler sayfası kendi uçlarını korur
    assert perm.allowed("expert", ["operations"], "GET", "/api/v1/operations/circuit-breaker")


def _classify(path: str) -> str:
    p = path.split("{")[0]
    if perm.is_public(p):
        return "PUBLIC"
    if perm._match_prefix(p, perm.ADMIN_ONLY_PREFIX):
        return "ADMIN"
    if perm.allowed("expert", [], "GET", p):
        return "COMMON"
    pages = [k for k in perm.PAGES if perm.allowed("expert", [k], "GET", p)]
    return ",".join(pages) if pages else "ADMIN"


# Uzmana hiçbir sayfa izniyle açılmayan, bilinçli olarak yalnız-admin bırakılan GET uçları.
# Yeni bir GET rotası eklendiğinde bu teste takılır: ya sayfa haritasına ya bu listeye eklenmeli.
ADMIN_ONLY_GET = {
    "/api/v1/operations/trade-geometry",
    "/api/v1/strategy", "/api/v1/news/calendar", "/api/v1/settings",
    "/api/v1/feed/biquote/raw", "/api/v1/journal/{day}", "/api/v1/logs/export", "/api/v1/smt/matrix",
    "/api/v1/operations/market-calendar",   # Ayarlar → Strateji (yalnız admin) — 07.12 taşıma
}


def test_route_walker_sees_included_routers():
    from src.api.main import create_app
    paths = {p for _, p in perm.iter_api_routes(create_app())}
    assert "/api/v1/strategy/pipeline" in paths and "/api/v1/bt/runs" in paths
    assert "/api/v1/signals-view/feed" in paths and "/api/v1/auth/login" in paths
    assert len(paths) > 60


def test_every_api_get_route_is_classified():
    from src.api.main import create_app
    seen = {}
    for methods, path in perm.iter_api_routes(create_app()):
        if "GET" in methods and path.startswith("/api/"):
            seen[path] = _classify(path)
    admin_only = {p for p, c in seen.items() if c == "ADMIN" and not p.startswith(("/api/v1/admin/", "/api/v1/settings"))}
    surprise = sorted(admin_only - ADMIN_ONLY_GET)
    assert not surprise, f"Sınıflandırılmamış GET rotaları (sayfa haritasına veya ADMIN_ONLY_GET'e ekle): {surprise}"
    assert seen["/api/v1/strategy/pipeline"] == "strategy"
    assert seen["/api/v1/me"] == "COMMON"


def test_every_mutation_route_is_admin_only_for_experts():
    from src.api.main import create_app
    writes = []
    for methods, path in perm.iter_api_routes(create_app()):
        for m in methods & {"POST", "PUT", "PATCH", "DELETE"}:
            writes.append((m, path))
    assert len(writes) >= 27
    leaked = [(m, p) for m, p in writes
              if perm.allowed("expert", list(perm.PAGES), m, p.replace("{", "").replace("}", ""))
              and not p.startswith(("/api/v1/me", "/api/v1/auth/"))]
    assert not leaked, leaked


def test_ws_event_filter():
    assert perm.allowed_events("admin", []) is None
    ev = perm.allowed_events("expert", ["cockpit"])
    assert ev is not None
    assert "market_tick" in ev and "positions_tick" in ev and "bt_job_progress" not in ev
    assert perm.allowed_events("expert", []) == {"market_tick", "radar_tick", "positions_tick"}


def test_scan_now_query_stripped_for_expert():
    assert perm.strip_heavy_query("expert", "/api/v1/screener/radar", b"scan_now=true") == b""
    assert perm.strip_heavy_query("expert", "/api/v1/screener/radar", b"a=1&scan_now=1&b=2") == b"a=1&b=2"
    assert perm.strip_heavy_query("admin", "/api/v1/screener/radar", b"scan_now=true") == b"scan_now=true"


# ---------------- uçtan uca kapı ----------------
def test_unauthenticated_requests_blocked(auth_env):
    client, *_ = auth_env
    assert client.get("/api/v1/strategy/pipeline").status_code == 401
    assert client.post("/api/v1/positions/close-all").status_code == 401
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert client.get("/login").status_code == 200
    assert client.get("/static/auth/login.js").status_code == 200
    assert client.get("/static/index.html", follow_redirects=False).status_code == 303
    assert client.get("/static/strategy.js", follow_redirects=False).status_code == 303
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/health").json() == {"status": "ok"}  # girişsiz: iç durum yok


def test_login_sets_httponly_cookie_and_me(auth_env):
    client, *_ = auth_env
    r = _login(client, "uzman1", EXPERT_PW)
    assert r.status_code == 200
    sc = r.headers["set-cookie"].lower()
    assert "httponly" in sc and "samesite=strict" in sc
    me = client.get("/api/v1/me").json()
    assert me["role"] == "expert" and me["pages"] == ["cockpit", "signals"]
    assert "page_catalog" in me


def test_bad_login_generic_message(auth_env):
    client, *_ = auth_env
    a = _login(client, "uzman1", "yanlis")
    b = _login(client, "yok_boyle", "yanlis")
    assert a.status_code == b.status_code == 401
    assert a.json()["detail"] == b.json()["detail"]


def test_expert_cannot_write_or_see_unpermitted(auth_env):
    client, store, _, _ = auth_env
    _login(client, "uzman1", EXPERT_PW)
    assert client.post("/api/v1/positions/close-all").status_code == 403
    assert client.post("/api/v1/autopilot/toggle").status_code == 403
    assert client.put("/api/v1/settings", json={}).status_code == 403
    assert client.get("/api/v1/settings").status_code == 403
    assert client.get("/api/v1/strategy/pipeline").status_code == 403
    assert client.get("/api/v1/admin/users").status_code == 403
    store.flush()
    denied = [a for a in store.list_access() if a["event"] == "DENIED"]
    assert len(denied) >= 6


def test_admin_manages_expert_pages_live(auth_env):
    client, store, _, expert = auth_env
    ex = TestClient(client.app)
    _login(ex, "uzman1", EXPERT_PW)
    assert ex.get("/api/v1/knowledge").status_code == 403
    _login(client, "admin", ADMIN_PW)
    r = client.put(f"/api/v1/admin/users/{expert['id']}", json={"pages": ["cockpit", "knowledge"]})
    assert r.status_code == 200 and r.json()["user"]["pages"] == ["cockpit", "knowledge"]
    store._user_cache.clear()
    assert ex.get("/api/v1/knowledge").status_code != 403
    assert ex.get("/api/v1/signals-view/feed").status_code == 403


def test_admin_create_and_disable_user(auth_env):
    client, store, *_ = auth_env
    _login(client, "admin", ADMIN_PW)
    r = client.post("/api/v1/admin/users", json={"username": "trader2", "pages": ["cockpit"]})
    assert r.status_code == 200
    tmp_pw = r.json()["temporary_password"]
    assert tmp_pw and len(tmp_pw) == 16
    uid = r.json()["user"]["id"]
    t2 = TestClient(client.app)
    assert _login(t2, "trader2", tmp_pw).status_code == 200
    assert t2.get("/api/v1/me").status_code == 200
    assert client.put(f"/api/v1/admin/users/{uid}", json={"active": False}).status_code == 200
    store._user_cache.clear()
    assert t2.get("/api/v1/me").status_code == 401
    assert client.post("/api/v1/admin/users", json={"username": "trader2"}).status_code == 409


def test_logout_revokes_session(auth_env):
    client, store, *_ = auth_env
    _login(client, "uzman1", EXPERT_PW)
    cookie = client.cookies.get(auth.COOKIE_NAME)
    assert client.post("/api/v1/auth/logout").status_code == 200
    store._user_cache.clear()
    replay = TestClient(client.app)
    replay.cookies.set(auth.COOKIE_NAME, cookie)
    assert replay.get("/api/v1/me").status_code == 401


def test_login_records_ip_device(auth_env):
    client, store, *_ = auth_env
    client.post("/api/v1/auth/login", json={"username": "uzman1", "password": EXPERT_PW},
                headers={"user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) Mobile Safari/604.1"})
    ev = store.list_logins()[0]
    assert ev["success"] == 1 and ev["device"] == "Mobil" and ev["os"] == "iOS"


def test_change_own_password(auth_env):
    client, *_ = auth_env
    _login(client, "uzman1", EXPERT_PW)
    r = client.post("/api/v1/me/password", json={"current_password": "yanlis", "new_password": "YeniSifre98765"})
    assert r.status_code == 400
    r = client.post("/api/v1/me/password", json={"current_password": EXPERT_PW, "new_password": "YeniSifre98765"})
    assert r.status_code == 200
    fresh = TestClient(client.app)
    assert _login(fresh, "uzman1", EXPERT_PW).status_code == 401
    assert _login(fresh, "uzman1", "YeniSifre98765").status_code == 200


def test_me_security_expert_sees_sessions_not_login_history(auth_env):
    client, *_ = auth_env
    _login(client, "uzman1", EXPERT_PW)
    r = client.get("/api/v1/me/security")
    assert r.status_code == 200
    d = r.json()
    assert d["show_logins"] is False and d["logins"] == []
    assert len(d["sessions"]) == 1 and d["sessions"][0]["current"] is True


def test_me_security_admin_keeps_login_history(auth_env):
    client, *_ = auth_env
    _login(client, "admin", ADMIN_PW)
    d = client.get("/api/v1/me/security").json()
    assert d["show_logins"] is True
    assert len(d["logins"]) >= 1 and d["logins"][0]["success"] == 1
    assert len(d["sessions"]) >= 1


def test_websocket_requires_session(auth_env):
    client, *_ = auth_env
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws") as ws:
            ws.receive_text()


def test_ws_hub_filters_events_per_connection():
    from src.api.websocket_hub import WebSocketHub

    class FakeWS:
        def __init__(self):
            self.sent = []

        async def accept(self):
            pass

        async def send_text(self, m):
            self.sent.append(m)

    async def run():
        hub = WebSocketHub()
        admin, expert = FakeWS(), FakeWS()
        await hub.connect(admin)  # type: ignore[arg-type]
        await hub.connect(expert, allowed_events={"market_tick"})  # type: ignore[arg-type]
        await hub.broadcast("market_tick", {})
        await hub.broadcast("bt_job_progress", {})
        return admin, expert

    admin, expert = asyncio.run(run())
    assert len(admin.sent) == 2 and len(expert.sent) == 1


def test_auth_off_keeps_legacy_open_behaviour(monkeypatch):
    monkeypatch.setenv("SINYALCI_AUTH_MODE", "off")
    from src.api.main import create_app
    c = TestClient(create_app())
    assert c.get("/api/v1/me").json()["role"] == "admin"


def test_cors_no_wildcard():
    from src.api.main import create_app
    c = TestClient(create_app())
    r = c.options("/api/v1/health", headers={"origin": "https://evil.example", "access-control-request-method": "GET"})
    assert r.headers.get("access-control-allow-origin") != "*"
    assert r.headers.get("access-control-allow-origin") != "https://evil.example"


# ---------------- yapay zekâ araçları için süreli, salt okunur erişim linki ----------------
def _link_token(resp):
    url = resp.json()["url"]
    assert "/l/" in url
    return url.split("/l/", 1)[1]


def test_access_link_admin_only_and_expert_target_only(auth_env):
    client, store, admin, expert = auth_env
    ex = TestClient(client.app)
    _login(ex, "uzman1", EXPERT_PW)
    assert ex.post(f"/api/v1/admin/users/{expert['id']}/access-link").status_code == 403
    _login(client, "admin", ADMIN_PW)
    assert client.post(f"/api/v1/admin/users/{admin['id']}/access-link").status_code == 422   # admin hesabına link yok
    assert client.post("/api/v1/admin/users/9999/access-link").status_code == 404
    for bad in (0, 169):
        assert client.post(f"/api/v1/admin/users/{expert['id']}/access-link?hours={bad}").status_code == 422
    r = client.post(f"/api/v1/admin/users/{expert['id']}/access-link?hours=24")
    assert r.status_code == 200
    body = r.json()
    assert body["hours"] == 24 and body["url"].startswith("http") and body["expires_at"]


def test_access_link_opens_read_only_session_without_login(auth_env):
    client, store, _, expert = auth_env
    _login(client, "admin", ADMIN_PW)
    tok = _link_token(client.post(f"/api/v1/admin/users/{expert['id']}/access-link?hours=2"))
    bot = TestClient(client.app)
    r = bot.get(f"/l/{tok}", follow_redirects=False)
    assert r.status_code == 200 and "location.replace" in r.text
    assert 'location.hash' in r.text and '"/"+' in r.text      # …/l/<jeton>#/backtest/deney/E19 → aynı ekran
    sc = r.headers["set-cookie"].lower()
    assert "httponly" in sc and "samesite=lax" in sc and "max-age=7200" in sc
    assert r.headers["cache-control"] == "no-store"
    assert "noindex" in r.headers.get("x-robots-tag", "")
    assert bot.get("/", follow_redirects=False).status_code == 200
    me = bot.get("/api/v1/me").json()
    assert me["role"] == "expert" and me["username"] == "uzman1"
    assert bot.post("/api/v1/positions/close-all").status_code == 403
    assert bot.post("/api/v1/control/panic_close").status_code == 403
    assert bot.get("/api/v1/settings").status_code == 403


def test_access_link_bad_expired_or_revoked_goes_to_login(auth_env, monkeypatch):
    client, store, _, expert = auth_env
    bot = TestClient(client.app)
    r = bot.get("/l/bozuk.jeton", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    _login(client, "admin", ADMIN_PW)
    tok = _link_token(client.post(f"/api/v1/admin/users/{expert['id']}/access-link?hours=1"))
    real_time = time.time
    monkeypatch.setattr(auth.time, "time", lambda: real_time() + 3601)
    assert bot.get(f"/l/{tok}", follow_redirects=False).status_code == 303
    monkeypatch.setattr(auth.time, "time", real_time)
    assert bot.get(f"/l/{tok}", follow_redirects=False).status_code == 200
    # mevcut "Oturumları kapat" linki ve onunla açılmış tarayıcıyı anında kapatır
    assert client.post(f"/api/v1/admin/users/{expert['id']}/revoke-sessions").status_code == 200
    store._user_cache.clear()
    assert bot.get("/api/v1/me").status_code == 401
    assert TestClient(client.app).get(f"/l/{tok}", follow_redirects=False).status_code == 303


def test_access_link_route_is_public_but_only_that_prefix():
    assert perm.is_public("/l/abc.def")
    assert not perm.is_public("/lx")
    assert not perm.is_public("/login2")
