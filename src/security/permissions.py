"""Erişim kuralları: sayfalar, sayfa → API haritası, yalnız-admin uçlar, WS olay → sayfa.

Varsayılan kapalı: haritada olmayan her uç yalnız admin'e açıktır.
`tests/security/test_permissions.py` her rotanın sınıflandırıldığını denetler.
"""
from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

# Uzmana verilebilen sayfalar (anahtar → etiket, strateji bilgisi içerir mi)
PAGES: Dict[str, Dict[str, object]] = {
    "cockpit": {"label": "Canlı Kokpit", "sensitive": False},
    "operations": {"label": "İşlemler", "sensitive": False},
    "signals": {"label": "Sinyaller (Canlı + Geçmiş)", "sensitive": False},
    "signals.backtest": {"label": "Sinyaller → Backtest", "sensitive": True},
    "strategy": {"label": "Strateji", "sensitive": True},
    "knowledge": {"label": "SMC Bilgi Bankası", "sensitive": False},
    "btlab": {"label": "Backtest Lab (yalnız görüntüleme)", "sensitive": True},
    "notes": {"label": "Notlar", "sensitive": True},
}

# Arayüz sekmesi → izin anahtarı (Ayarlar her girişte açıktır; içinde uzman yalnız 'Kullanıcı' sayfasını görür)
TAB_PAGE = {
    "cockpit": "cockpit", "operations": "operations", "signals": "signals",
    "strategy": "strategy", "knowledge": "knowledge", "btlab": "btlab",
    "notes": "notes",
}

PUBLIC_EXACT = {"/login", "/logout", "/api/v1/auth/login", "/api/v1/health", "/favicon.ico"}
PUBLIC_PREFIX = ("/static/auth/", "/l/")   # /l/<jeton>: süreli salt okunur erişim linki (jeton imzalı)

# Giriş yapmış herkes (GET): kabuk, kenar çubuğu parite listesi, başlık haber rozeti, kendi hesabı
COMMON_GET: Tuple[str, ...] = (
    "/", "/static/", "/api/v1/me", "/api/v1/strategy/watchlist", "/api/v1/market/chart-config",
    "/api/v1/news/status",
    # Sağ kenar çubuğu her sekmede görünür: kasa kartı, parite kartları (radar), pozisyon rozetleri
    "/api/v1/operations/summary", "/api/v1/screener/radar", "/api/v1/positions",
)
# Giriş yapmış herkes (yazma): yalnız kendi hesabı
COMMON_WRITE: Tuple[str, ...] = ("/api/v1/auth/logout", "/api/v1/me/password", "/api/v1/me/sessions/",
                                 "/api/v1/me/page-open")

# Sayfa → izin verilen GET önekleri (sekmelerin fetch çağrılarından türetildi; test ile eşlenir)
PAGE_API_MAP: Dict[str, Tuple[str, ...]] = {
    "cockpit": ("/api/v1/market/state", "/api/v1/logs", "/api/v1/feed/status", "/api/v1/screener/radar",
                "/api/v1/positions"),
    "operations": ("/api/v1/operations/summary", "/api/v1/signals", "/api/v1/logs", "/api/v1/daily-stats",
                   "/api/v1/operations/circuit-breaker", "/api/v1/positions", "/api/v1/screener/radar"),
    "signals": ("/api/v1/signals-view/feed", "/api/v1/signals-view/signal/", "/api/v1/signals-view/trade/",
                "/api/v1/signals-view/live/", "/api/v1/positions", "/api/v1/screener/radar"),
    "signals.backtest": ("/api/v1/signals-view/bt/",),
    "strategy": ("/api/v1/strategy/pipeline",),   # zincir ayarları Ayarlar → Strateji'de (yalnız admin)
    "knowledge": ("/api/v1/knowledge",),
    "btlab": ("/api/v1/bt/", "/api/v1/signals-view/bt/"),
    "notes": ("/api/v1/notes",),
}

# Ön ek eşleşmesinde istisnalar: bu yollar sayfa iznine rağmen yalnız admin
ADMIN_ONLY_PREFIX: Tuple[str, ...] = (
    "/api/v1/settings", "/api/v1/admin/", "/api/v1/logs/export", "/docs", "/redoc", "/openapi.json",
)

# WS olayı → onu görebilen sayfalar (admin hepsini alır)
WS_EVENT_PAGES: Dict[str, Tuple[str, ...]] = {
    "market_tick": ("*",),          # kenar çubuğu canlı fiyatları, radar ve pozisyon rozetleri her sekmede
    "radar_tick": ("*",),
    "positions_tick": ("*",),
    "signals_tick": ("signals", "operations"),
    "audit_event": ("operations", "cockpit"),
    "bt_job_progress": ("btlab",),
}


def _match_prefix(path: str, prefixes: Iterable[str]) -> bool:
    for p in prefixes:
        if p.endswith("/") and p != "/":
            if path.startswith(p):
                return True
        elif path == p or path.startswith(p + "/") or (p == "/api/v1/logs" and path.startswith(p)):
            return True
    return False


def is_public(path: str) -> bool:
    return path in PUBLIC_EXACT or path.startswith(PUBLIC_PREFIX)


def normalize_pages(pages: Optional[Iterable[str]]) -> List[str]:
    return sorted({p for p in (pages or []) if p in PAGES})


def allowed(role: str, pages: Iterable[str], method: str, path: str) -> bool:
    """İstek bu kullanıcıya açık mı? (admin her şey; uzman yalnız GET + izinli sayfalar)"""
    if role == "admin":
        return True
    method = method.upper()
    if method in ("POST", "PUT", "PATCH", "DELETE"):
        return _match_prefix(path, COMMON_WRITE)
    if method not in ("GET", "HEAD", "OPTIONS"):
        return False
    if _match_prefix(path, ADMIN_ONLY_PREFIX):
        return False
    if path == "/" or _match_prefix(path, COMMON_GET):
        return True
    for page in pages or []:
        if _match_prefix(path, PAGE_API_MAP.get(page, ())):
            return True
    return False


def allowed_events(role: str, pages: Iterable[str]) -> Optional[Set[str]]:
    """None = tüm olaylar (admin)."""
    if role == "admin":
        return None
    ps = set(pages or [])
    return {ev for ev, owners in WS_EVENT_PAGES.items() if "*" in owners or ps.intersection(owners)}


_SCAN_NOW = re.compile(r"(^|&)scan_now=(1|true|yes)(&|$)", re.I)


def strip_heavy_query(role: str, path: str, query: bytes) -> bytes:
    """Uzmanın ağır tarama tetiklemesini yok say (radar scan_now)."""
    if role == "admin" or path != "/api/v1/screener/radar" or not query:
        return query
    q = query.decode("latin-1")
    return _SCAN_NOW.sub(lambda m: m.group(1) if m.group(3) else "", q).encode("latin-1")


def iter_api_routes(app):
    """(yöntemler, yol) — FastAPI'nin iç içe `_IncludedRouter` kapsayıcıları açılarak (sürüm bağımsız)."""
    from fastapi.routing import APIRoute

    def walk(routes, prefix=""):
        for r in routes:
            if isinstance(r, APIRoute):
                yield set(r.methods or ()) - {"HEAD"}, (prefix + r.path) if not r.path.startswith(prefix or "\0") else r.path
            elif hasattr(r, "original_router"):
                ctx = getattr(r, "include_context", None)
                yield from walk(r.original_router.routes, prefix + (getattr(ctx, "prefix", "") or ""))

    yield from walk(app.routes)

