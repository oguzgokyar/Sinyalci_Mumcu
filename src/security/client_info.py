"""İstemci bilgisi: gerçek IP (yalnız güvenilir proxy'den gelen X-Forwarded-For), cihaz/OS/tarayıcı, yaklaşık konum.

Konum yalnız girişte, yerel (mmap) GeoIP veritabanından sorgulanır; IP hiçbir dış servise gönderilmez.
Veritabanı yoksa konum 'bilinmiyor' döner, giriş etkilenmez.
"""
from __future__ import annotations

import ipaddress
import os
import re
from pathlib import Path
from typing import Any, Dict, Optional

TRUSTED_PROXY_NETS = [ipaddress.ip_network(n) for n in os.environ.get(
    "SINYALCI_TRUSTED_PROXIES", "10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.0/8,::1/128").split(",") if n.strip()]


def _trusted(peer: Optional[str]) -> bool:
    try:
        ip = ipaddress.ip_address(peer or "")
    except ValueError:
        return False
    return any(ip in n for n in TRUSTED_PROXY_NETS)


def client_ip(peer: Optional[str], headers: Dict[str, str]) -> Optional[str]:
    """Doğrudan bağlantı güvenilir proxy değilse başlıklar yok sayılır (sahte XFF engeli)."""
    if not _trusted(peer):
        return peer
    xff = headers.get("x-forwarded-for") or ""
    hops = [h.strip() for h in xff.split(",") if h.strip()]
    for hop in reversed(hops):          # sağdan ilk güvenilmeyen adres = istemci
        try:
            ipaddress.ip_address(hop)
        except ValueError:
            continue
        if not _trusted(hop):
            return hop
    real = (headers.get("x-real-ip") or "").strip()
    if real:
        return real
    return hops[0] if hops else peer


_OS = [("iOS", r"iPhone|iPad|iPod"), ("Android", r"Android"), ("Windows", r"Windows NT"),
       ("macOS", r"Macintosh|Mac OS X"), ("Linux", r"Linux|X11")]
_BROWSER = [("Edge", r"Edg/"), ("Opera", r"OPR/|Opera"), ("Samsung", r"SamsungBrowser"),
            ("Chrome", r"Chrome/|CriOS/"), ("Firefox", r"Firefox/|FxiOS/"), ("Safari", r"Safari/")]


def parse_user_agent(ua: Optional[str]) -> Dict[str, str]:
    ua = ua or ""
    os_name = next((n for n, p in _OS if re.search(p, ua)), "Bilinmiyor")
    browser = next((n for n, p in _BROWSER if re.search(p, ua)), "Bilinmiyor")
    if re.search(r"iPad|Tablet", ua) or (os_name == "Android" and "Mobile" not in ua):
        device = "Tablet"
    elif re.search(r"Mobi|iPhone|Android", ua):
        device = "Mobil"
    elif ua:
        device = "Masaüstü"
    else:
        device = "Bilinmiyor"
    return {"device": device, "os": os_name, "browser": browser}


_READER: Dict[str, Any] = {"path": None, "reader": None}


def geo_db_path() -> Path:
    return Path(os.environ.get("SINYALCI_GEOIP_DB", "data/geoip/dbip-city-lite.mmdb"))


def _reader():
    p = geo_db_path()
    if _READER["path"] == str(p):
        return _READER["reader"]
    reader = None
    if p.exists():
        try:
            import maxminddb  # type: ignore[import-not-found]  # yerel GeoIP okuyucu (onaylı bağımlılık)
            reader = maxminddb.open_database(str(p), maxminddb.MODE_MMAP)
        except Exception:
            reader = None
    _READER.update(path=str(p), reader=reader)
    return reader


def geo_lookup(ip: Optional[str]) -> Dict[str, Optional[str]]:
    out: Dict[str, Optional[str]] = {"country": None, "city": None}
    try:
        addr = ipaddress.ip_address(ip or "")
    except ValueError:
        return out
    if addr.is_private or addr.is_loopback:
        out["country"] = "Yerel ağ"
        return out
    r = _reader()
    if r is None:
        return out
    try:
        rec = r.get(str(addr)) or {}
        c = rec.get("country") or {}
        out["country"] = c.get("iso_code") or (c.get("names") or {}).get("en")
        city = rec.get("city") or {}
        names = city.get("names") or {}
        out["city"] = names.get("tr") or names.get("en")
    except Exception:
        pass
    return out


def client_info(peer: Optional[str], headers: Dict[str, str], with_geo: bool = True) -> Dict[str, Any]:
    ip = client_ip(peer, headers)
    ua = headers.get("user-agent", "")
    info: Dict[str, Any] = {"ip": ip, "user_agent": ua, **parse_user_agent(ua)}
    info.update(geo_lookup(ip) if with_geo else {"country": None, "city": None})
    return info
