"""Markdown not deposu: <UUID>.md dosyaları ve YAML frontmatter.

Her not `data/notes/<UUID>.md` altında UTF-8 olarak saklanır; birincil kaynak
yalnızca dosya sistemidir. Test ortamında `SINYALCI_NOTES_DIR` ile izole edilir.
Yazma ve silme işlemleri `.notes.lock` üzerinde `fcntl.flock` ile sıralanır;
revizyonlar ham dosya baytlarının SHA-256 özeti ile denetlenir.

Not: Uygulama dışı editörlerin `flock` kilidine uymaması halinde son-an
revizyon kontrolü riski azaltır ancak eşzamanlı harici yazmalara mutlak
garanti vermez.
"""
from __future__ import annotations

import errno
import fcntl
import hashlib
import hmac
import os
import re
import stat
import unicodedata
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]

MAX_TITLE_LEN = 160
MAX_TAG_LEN = 40
MAX_TAGS = 20
MAX_CONTENT_BYTES = 200 * 1024
MAX_FILE_BYTES = 240 * 1024

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)


class NotesError(Exception):
    status_code: int = 400
    code: str = "NOTES_ERROR"

    def __init__(self, detail: str, *, code: Optional[str] = None, status_code: Optional[int] = None):
        super().__init__(detail)
        self.detail = detail
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code


class NoteValidationError(NotesError):
    status_code = 422
    code = "NOTE_VALIDATION_ERROR"


class NoteNotFoundError(NotesError):
    status_code = 404
    code = "NOTE_NOT_FOUND"


class NoteConflictError(NotesError):
    status_code = 409
    code = "NOTE_CONFLICT"


class NoteMalformedError(NotesError):
    status_code = 422
    code = "NOTE_MALFORMED"


class NoteStorageError(NotesError):
    status_code = 503
    code = "NOTE_STORAGE_ERROR"


def default_notes_dir() -> Path:
    env_dir = os.environ.get("SINYALCI_NOTES_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    return PROJECT_ROOT / "data" / "notes"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _tag_key(tag: str) -> str:
    return unicodedata.normalize("NFC", tag.strip()).casefold()


def _single_line_valid(text: str) -> bool:
    return not any(unicodedata.category(c) in {"Cc", "Cs", "Zl", "Zp"} for c in text)


def _normalize_title(title: Any) -> str:
    if not isinstance(title, str):
        raise NoteValidationError("Başlık metin olmalıdır.")
    if not _single_line_valid(title):
        raise NoteValidationError("Başlık tek satır olmalıdır.")
    cleaned = unicodedata.normalize("NFC", title.strip())
    if not cleaned:
        raise NoteValidationError("Başlık boş olamaz.")
    if len(cleaned) > MAX_TITLE_LEN:
        raise NoteValidationError(f"Başlık en fazla {MAX_TITLE_LEN} karakter olabilir.")
    return cleaned


def _normalize_tags(tags: Any) -> List[str]:
    if tags is None:
        return []
    if not isinstance(tags, list):
        raise NoteValidationError("Etiketler liste olmalıdır.")
    seen: set[str] = set()
    out: List[str] = []
    for raw in tags:
        if not isinstance(raw, str):
            raise NoteValidationError("Her etiket metin olmalıdır.")
        if not _single_line_valid(raw):
            raise NoteValidationError("Etiket satır sonu içeremez.")
        cleaned = unicodedata.normalize("NFC", raw.strip())
        if not cleaned:
            continue
        if len(cleaned) > MAX_TAG_LEN:
            raise NoteValidationError(f"Etiket en fazla {MAX_TAG_LEN} karakter olabilir.")
        key = _tag_key(cleaned)
        if key in seen:
            continue
        seen.add(key)
        out.append(cleaned)
    if len(out) > MAX_TAGS:
        raise NoteValidationError(f"En fazla {MAX_TAGS} etiket eklenebilir.")
    return out


def _validate_content(content: Any) -> str:
    if not isinstance(content, str):
        raise NoteValidationError("Not içeriği metin olmalıdır.")
    if "\x00" in content:
        raise NoteValidationError("Not içeriği geçersiz karakter içeremez.")
    try:
        encoded = content.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise NoteValidationError("Not içeriği geçerli Unicode olmalıdır.") from exc
    if len(encoded) > MAX_CONTENT_BYTES:
        raise NoteValidationError("Not içeriği en fazla 200 KiB olabilir.")
    return content


def _validate_note_id(note_id: Any) -> str:
    raw = str(note_id)
    if not _UUID_RE.fullmatch(raw):
        raise NoteValidationError("Geçersiz not kimliği.")
    return raw.lower()


def _validate_revision(revision: Any) -> str:
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{64}", revision):
        raise NoteValidationError("Geçerli SHA-256 revizyonu zorunludur.")
    return revision


def _parse_iso_timestamp(val: Any) -> Tuple[str, float]:
    if isinstance(val, datetime):
        dt = val if val.tzinfo is not None else val.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        return dt_utc.isoformat(), dt_utc.timestamp()
    if isinstance(val, str) and val.strip():
        s = val.strip()
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError as exc:
            raise NoteMalformedError("Geçersiz tarih biçimi.") from exc
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        return s, dt_utc.timestamp()
    raise NoteMalformedError("Eksik tarih alanı.")


def _serialize_note(meta: Dict[str, Any], content: str) -> bytes:
    ordered = {
        "id": meta["id"],
        "title": meta["title"],
        "tags": meta["tags"],
        "created_at": meta["created_at"],
        "updated_at": meta["updated_at"],
    }
    fm_yaml = yaml.safe_dump(
        ordered,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    ).rstrip("\n")
    raw_text = f"---\n{fm_yaml}\n---\n{content}"
    encoded = raw_text.encode("utf-8")
    if len(encoded) > MAX_FILE_BYTES:
        raise NoteValidationError("Not dosyası boyut sınırını aşıyor.")
    return encoded


def _parse_note_bytes(raw: bytes, expected_id: Optional[str] = None) -> Tuple[Dict[str, Any], str, float]:
    if len(raw) > MAX_FILE_BYTES:
        raise NoteMalformedError("Not dosyası izin verilen boyutu aşıyor.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise NoteMalformedError("Not dosyası geçerli UTF-8 değil.") from exc

    lines = text.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != "---":
        raise NoteMalformedError("Not ön verisi (frontmatter) eksik.")

    end_idx: Optional[int] = None
    for idx in range(1, len(lines)):
        if lines[idx].rstrip("\r\n") == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise NoteMalformedError("Not ön verisi (frontmatter) kapatılmamış.")

    fm_text = "".join(lines[1:end_idx])
    try:
        loaded = yaml.safe_load(fm_text)
    except yaml.YAMLError as exc:
        raise NoteMalformedError("Not YAML ön verisi bozuk.") from exc

    if not isinstance(loaded, dict):
        raise NoteMalformedError("Not YAML ön verisi sözlük olmalıdır.")

    raw_id = loaded.get("id")
    if not isinstance(raw_id, str) or not _UUID_RE.fullmatch(raw_id.strip()):
        raise NoteMalformedError("Not kimliği geçersiz.")
    norm_id = raw_id.strip().lower()
    if expected_id is not None and norm_id != expected_id:
        raise NoteMalformedError("Not kimliği dosya adıyla uyuşmuyor.")

    try:
        title = _normalize_title(loaded.get("title"))
        tags = _normalize_tags(loaded.get("tags", []))
    except NoteValidationError as exc:
        raise NoteMalformedError(exc.detail) from exc

    created_at, _ = _parse_iso_timestamp(loaded.get("created_at"))
    updated_at, updated_ts = _parse_iso_timestamp(loaded.get("updated_at"))
    body = "".join(lines[end_idx + 1 :])
    rev = hashlib.sha256(raw).hexdigest()

    record = {
        "id": norm_id,
        "title": title,
        "tags": tags,
        "created_at": created_at,
        "updated_at": updated_at,
        "revision": rev,
    }
    return record, body, updated_ts


def _fsync_dir(directory: Path) -> None:
    try:
        dfd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        pass


class NotesStore:
    def __init__(self, root: Optional[Path | str] = None):
        self.root = Path(root) if root is not None else default_notes_dir()

    def _assert_safe_root(self) -> Path:
        if self.root.is_symlink():
            raise NoteValidationError("Not kökü sembolik bağ olamaz.")
        return self.root.resolve()

    def _ensure_root_dir(self) -> Path:
        if self.root.is_symlink():
            raise NoteValidationError("Not kökü sembolik bağ olamaz.")
        try:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError as exc:
            raise NoteStorageError("Not dizini oluşturulamadı.") from exc
        if self.root.is_symlink():
            raise NoteValidationError("Not kökü sembolik bağ olamaz.")
        return self.root.resolve()

    def _safe_note_path(self, note_id: str) -> Path:
        norm_id = _validate_note_id(note_id)
        root_resolved = self._assert_safe_root()
        path = self.root / f"{norm_id}.md"
        if path.is_symlink():
            raise NoteValidationError("Sembolik bağ not dosyaları desteklenmez.")
        try:
            parent = path.resolve().parent
        except OSError as exc:
            raise NoteStorageError("Not yolu okunamadı.") from exc
        if parent != root_resolved:
            raise NoteValidationError("Geçersiz not yolu.")
        if path.exists() and not path.is_file():
            raise NoteValidationError("Not normal bir dosya olmalıdır.")
        return path

    def _safe_trash_dir(self) -> Path:
        root_resolved = self._assert_safe_root()
        trash = self.root / ".trash"
        if trash.is_symlink():
            raise NoteValidationError("Çöp dizini sembolik bağ olamaz.")
        try:
            trash.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError as exc:
            raise NoteStorageError("Çöp dizini oluşturulamadı.") from exc
        if trash.is_symlink() or trash.resolve().parent != root_resolved:
            raise NoteValidationError("Geçersiz çöp dizini.")
        return trash

    @contextmanager
    def _locked(self) -> Iterator[None]:
        root_resolved = self._ensure_root_dir()
        lock_path = self.root / ".notes.lock"
        if lock_path.is_symlink() or lock_path.resolve().parent != root_resolved:
            raise NoteValidationError("Geçersiz kilit dosyası.")
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | _O_NOFOLLOW, 0o600)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise NoteValidationError("Kilit dosyası sembolik bağ olamaz.") from exc
            raise NoteStorageError("Not kilidi açılamadı.") from exc
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def _read_note_bytes(self, path: Path) -> bytes:
        root_resolved = self._assert_safe_root()
        if path.is_symlink() or path.resolve().parent != root_resolved:
            raise NoteValidationError("Sembolik bağ veya kök dışı yol reddedildi.")
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | _O_NOFOLLOW)
        except FileNotFoundError as exc:
            raise NoteNotFoundError("Not bulunamadı.") from exc
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise NoteValidationError("Sembolik bağ not dosyaları desteklenmez.") from exc
            if exc.errno == errno.ENOENT:
                raise NoteNotFoundError("Not bulunamadı.") from exc
            raise NoteStorageError("Not dosyası okunamadı.") from exc
        try:
            with os.fdopen(fd, "rb") as f:
                if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                    raise NoteValidationError("Not normal bir dosya olmalıdır.")
                data = f.read(MAX_FILE_BYTES + 1)
        except OSError as exc:
            raise NoteStorageError("Not dosyası okunamadı.") from exc
        if len(data) > MAX_FILE_BYTES:
            raise NoteMalformedError("Not dosyası izin verilen boyutu aşıyor.")
        return data

    def _atomic_write_bytes(self, target: Path, data: bytes) -> None:
        tmp_path = self.root / f".tmp-{uuid.uuid4().hex}.md"
        fd: Optional[int] = None
        try:
            fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as f:
                fd = None
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, target)
            _fsync_dir(self.root)
        except OSError as exc:
            raise NoteStorageError("Not dosyası diske yazılamadı.") from exc
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    def list_notes(
        self,
        *,
        q: Optional[str] = None,
        tag: Optional[str] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Dict[str, Any]:
        if self.root.is_symlink():
            raise NoteValidationError("Not kökü sembolik bağ olamaz.")
        if not self.root.exists():
            return {
                "items": [],
                "total": 0,
                "offset": offset,
                "limit": limit,
                "has_more": False,
                "available_tags": [],
                "malformed_count": 0,
                "malformed": [],
            }

        root_resolved = self._assert_safe_root()
        records: List[Tuple[float, Dict[str, Any]]] = []
        tag_display_map: Dict[str, str] = {}
        malformed: List[Dict[str, str]] = []

        try:
            entries = sorted(self.root.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            raise NoteStorageError("Not dizini okunamadı.") from exc
        for entry in entries:
            if entry.name.startswith("."):
                continue
            if entry.is_symlink():
                if entry.name.endswith(".md"):
                    malformed.append({"name": entry.name, "code": "SYMLINK_REJECTED"})
                continue
            if entry.is_dir() or not entry.name.endswith(".md"):
                continue
            stem = entry.stem
            if not _UUID_RE.fullmatch(stem):
                malformed.append({"name": entry.name, "code": "INVALID_FILENAME"})
                continue
            try:
                if entry.resolve().parent != root_resolved:
                    raise NoteValidationError("Geçersiz not yolu.")
                raw = self._read_note_bytes(entry)
                meta, _, updated_ts = _parse_note_bytes(raw, expected_id=stem.lower())
            except NotesError as exc:
                malformed.append({"name": entry.name, "code": exc.code})
                continue
            except OSError:
                malformed.append({"name": entry.name, "code": "NOTE_STORAGE_ERROR"})
                continue

            records.append((updated_ts, meta))

        records.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
        for _, meta in records:
            for t in meta["tags"]:
                tag_display_map.setdefault(_tag_key(t), t)

        q_norm = unicodedata.normalize("NFC", q.strip()).casefold() if q and q.strip() else ""
        tag_norm = _tag_key(tag) if tag and tag.strip() else ""

        filtered: List[Dict[str, Any]] = []
        for _, meta in records:
            if q_norm and q_norm not in meta["title"].casefold():
                continue
            if tag_norm and not any(_tag_key(t) == tag_norm for t in meta["tags"]):
                continue
            filtered.append(meta)

        total = len(filtered)
        page = filtered[offset : offset + limit]
        available_tags = sorted(tag_display_map.values(), key=lambda t: t.casefold())

        return {
            "items": page,
            "total": total,
            "offset": offset,
            "limit": limit,
            "has_more": (offset + len(page)) < total,
            "available_tags": available_tags,
            "malformed_count": len(malformed),
            "malformed": malformed,
        }

    def get_note(self, note_id: str) -> Dict[str, Any]:
        norm_id = _validate_note_id(note_id)
        if self.root.is_symlink():
            raise NoteValidationError("Not kökü sembolik bağ olamaz.")
        if not self.root.exists():
            raise NoteNotFoundError("Not bulunamadı.")
        path = self._safe_note_path(norm_id)
        raw = self._read_note_bytes(path)
        meta, body, _ = _parse_note_bytes(raw, expected_id=norm_id)
        return {**meta, "content": body}

    def create_note(
        self,
        *,
        title: str,
        tags: Optional[List[str]] = None,
        content: str = "",
    ) -> Dict[str, Any]:
        norm_title = _normalize_title(title)
        norm_tags = _normalize_tags(tags if tags is not None else [])
        norm_content = _validate_content(content)

        with self._locked():
            note_id = str(uuid.uuid4())
            now = _utc_now_iso()
            meta = {
                "id": note_id,
                "title": norm_title,
                "tags": norm_tags,
                "created_at": now,
                "updated_at": now,
            }
            raw = _serialize_note(meta, norm_content)
            path = self._safe_note_path(note_id)
            self._atomic_write_bytes(path, raw)
            rev = hashlib.sha256(raw).hexdigest()
            return {**meta, "content": norm_content, "revision": rev}

    def update_note(
        self,
        note_id: str,
        *,
        title: str,
        tags: Optional[List[str]] = None,
        content: str = "",
        revision: str,
    ) -> Dict[str, Any]:
        norm_id = _validate_note_id(note_id)
        norm_title = _normalize_title(title)
        norm_tags = _normalize_tags(tags if tags is not None else [])
        norm_content = _validate_content(content)
        norm_rev = _validate_revision(revision)

        if self.root.is_symlink():
            raise NoteValidationError("Not kökü sembolik bağ olamaz.")
        if not self.root.exists():
            raise NoteNotFoundError("Not bulunamadı.")

        with self._locked():
            path = self._safe_note_path(norm_id)
            existing_raw = self._read_note_bytes(path)
            current_rev = hashlib.sha256(existing_raw).hexdigest()
            if not hmac.compare_digest(current_rev, norm_rev):
                raise NoteConflictError("Not başka bir işlem tarafından güncellendi; yeniden yükleyin.")

            existing_meta, _, _ = _parse_note_bytes(existing_raw, expected_id=norm_id)
            now = _utc_now_iso()
            meta = {
                "id": norm_id,
                "title": norm_title,
                "tags": norm_tags,
                "created_at": existing_meta["created_at"],
                "updated_at": now,
            }
            new_raw = _serialize_note(meta, norm_content)
            self._atomic_write_bytes(path, new_raw)
            rev = hashlib.sha256(new_raw).hexdigest()
            return {**meta, "content": norm_content, "revision": rev}

    def delete_note(self, note_id: str, *, revision: str) -> None:
        norm_id = _validate_note_id(note_id)
        norm_rev = _validate_revision(revision)

        if self.root.is_symlink():
            raise NoteValidationError("Not kökü sembolik bağ olamaz.")
        if not self.root.exists():
            raise NoteNotFoundError("Not bulunamadı.")

        with self._locked():
            path = self._safe_note_path(norm_id)
            existing_raw = self._read_note_bytes(path)
            current_rev = hashlib.sha256(existing_raw).hexdigest()
            if not hmac.compare_digest(current_rev, norm_rev):
                raise NoteConflictError("Not başka bir işlem tarafından güncellendi; silme iptal edildi.")

            trash_dir = self._safe_trash_dir()
            trash_path = trash_dir / f"{norm_id}--{uuid.uuid4().hex[:12]}.md"
            if trash_path.is_symlink() or trash_path.resolve().parent != trash_dir.resolve():
                raise NoteValidationError("Geçersiz çöp yolu.")
            try:
                os.replace(path, trash_path)
                _fsync_dir(trash_dir)
                _fsync_dir(self.root)
            except OSError as exc:
                raise NoteStorageError("Not çöp dizinine taşınamadı.") from exc
