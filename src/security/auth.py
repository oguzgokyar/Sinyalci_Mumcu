"""Kimlik doğrulama çekirdeği: şifre özeti (scrypt) ve imzalı oturum çerezi (HMAC-SHA256).

Yalnız standart kütüphane kullanılır. Çerez içeriği: base64url(json(payload)) + "." + base64url(hmac).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any, Dict, Optional

COOKIE_NAME = "sinyalci_session"
SESSION_TTL_SEC = 12 * 3600
_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2 ** 14, 8, 1


def auth_enabled() -> bool:
    """Üretimde varsayılan açık; testler conftest ile kapatır (acil geri dönüş de aynı anahtar)."""
    return os.environ.get("SINYALCI_AUTH_MODE", "on").strip().lower() not in ("off", "0", "false")


def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ---------------- şifre ----------------
def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Şifre boş olamaz")
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${_b64e(salt)}${_b64e(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt_s, dk_s = stored.split("$")
        if algo != "scrypt":
            return False
        dk = hashlib.scrypt((password or "").encode("utf-8"), salt=_b64d(salt_s),
                            n=int(n), r=int(r), p=int(p), dklen=len(_b64d(dk_s)))
        return hmac.compare_digest(dk, _b64d(dk_s))
    except Exception:
        return False


def generate_password(length: int = 16) -> str:
    """Okunabilir güçlü şifre (karışan karakterler yok)."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.isdigit() for c in pw) and any(c.isupper() for c in pw) and any(c.islower() for c in pw):
            return pw


# ---------------- gizli anahtar ----------------
_SECRET_CACHE: Dict[str, bytes] = {}


def secret_path() -> Path:
    return Path(os.environ.get("SINYALCI_SESSION_SECRET_FILE", "data/auth_secret"))


def get_secret() -> bytes:
    env = os.environ.get("SINYALCI_SESSION_SECRET")
    if env:
        return env.encode("utf-8")
    p = secret_path()
    key = str(p.resolve())
    if key in _SECRET_CACHE:
        return _SECRET_CACHE[key]
    if p.exists():
        val = p.read_bytes().strip()
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        val = secrets.token_hex(32).encode("ascii")
        fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(val)
    if len(val) < 32:
        raise RuntimeError("Oturum anahtarı çok kısa")
    _SECRET_CACHE[key] = val
    return val


# ---------------- oturum çerezi ----------------
def sign_session(payload: Dict[str, Any], secret: Optional[bytes] = None, ttl: int = SESSION_TTL_SEC) -> str:
    data = dict(payload)
    data.setdefault("exp", int(time.time()) + ttl)
    body = _b64e(json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    sig = hmac.new(secret or get_secret(), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64e(sig)}"


def read_session(token: Optional[str], secret: Optional[bytes] = None) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    try:
        body, sig = token.rsplit(".", 1)
        exp_sig = hmac.new(secret or get_secret(), body.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(exp_sig, _b64d(sig)):
            return None
        data = json.loads(_b64d(body))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        return data
    except Exception:
        return None
