"""Notlar için kilitli, doğrulanmış yerel ZIP yedeği. LLM/ağ bağımlılığı yok."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import sys
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path('/opt/data/backups/sinyalci-notes')


def verify_archive(archive: Path) -> int:
    """Arşivi geçici dizine güvenli şekilde geri okuyup tüm hash'leri doğrula."""
    with zipfile.ZipFile(archive) as z, tempfile.TemporaryDirectory(prefix='notes_restore_') as tmp:
        manifest = json.loads(z.read('manifest.json'))
        for name, digest in manifest.items():
            target = Path(tmp) / name
            if not name.startswith('notes/') or not target.resolve().is_relative_to(Path(tmp).resolve()):
                raise ValueError('Geçersiz yedek yolu')
            content = z.read(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                raise ValueError('Yedek doğrulama hatası')
        return len(manifest)


def backup_notes(root: Path, output: Path) -> Path:
    if root.is_symlink():
        raise ValueError('Not kökü sembolik bağ olamaz')
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    target = output / f'notes-{stamp}-{uuid.uuid4().hex[:8]}.zip'
    temp = output / f'.{target.name}.part'
    fd = os.open(root / '.notes.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH)
        manifest = {}
        outfd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(outfd, 'wb') as stream:
            with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as z:
                files = list(root.glob('*.md'))
                trash = root / '.trash'
                if trash.is_symlink():
                    raise ValueError('Çöp dizini sembolik bağ olamaz')
                if trash.exists():
                    files += list(trash.glob('*.md'))
                for path in sorted(files):
                    if path.is_symlink() or not path.is_file():
                        raise ValueError('Yalnız normal not dosyaları yedeklenebilir')
                    name = 'notes/' + path.relative_to(root).as_posix()
                    content = path.read_bytes()
                    z.writestr(name, content)
                    manifest[name] = hashlib.sha256(content).hexdigest()
                z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False))
            stream.flush()
            os.fsync(stream.fileno())
        verify_archive(temp)
        os.replace(temp, target)
        return target
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
        temp.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(os.environ.get('SINYALCI_NOTES_DIR', str(ROOT / 'data/notes'))))
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args()
    try:
        archive = backup_notes(args.root, args.output)
        if not args.quiet:
            print(json.dumps({'archive': str(archive), 'verified_files': verify_archive(archive)}))
        return 0
    except Exception:
        print('NOTLAR YEDEKLEME HATASI: yedek oluşturulamadı/doğrulanamadı.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
