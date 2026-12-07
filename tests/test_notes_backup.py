"""Not yedeği güvenlik ve geri yükleme kanıtı (yalnız geçici veri)."""
import importlib.util
import zipfile
from pathlib import Path


def _module():
    p = Path(__file__).resolve().parents[1] / 'scripts' / 'notes_backup.py'
    spec = importlib.util.spec_from_file_location('notes_backup', p)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_backup_preserves_active_and_trash_and_verifies_restore(tmp_path):
    mod = _module()
    root = tmp_path / 'notes'
    root.mkdir()
    (root / 'active.md').write_text('Türkçe not', encoding='utf-8')
    (root / '.trash').mkdir()
    (root / '.trash' / 'deleted.md').write_text('Silinen', encoding='utf-8')
    archive = mod.backup_notes(root, tmp_path / 'backups')
    assert archive.exists()
    assert archive.stat().st_mode & 0o077 == 0
    assert mod.verify_archive(archive) == 2
    with zipfile.ZipFile(archive) as z:
        assert z.read('notes/active.md').decode('utf-8') == 'Türkçe not'
        assert z.read('notes/.trash/deleted.md').decode('utf-8') == 'Silinen'
        assert 'notes/.notes.lock' not in z.namelist()


def test_backup_rejects_symlink_without_following(tmp_path):
    import pytest
    mod = _module()
    root = tmp_path / 'notes'
    root.mkdir()
    (tmp_path / 'outside').write_text('private')
    (root / 'link.md').symlink_to(tmp_path / 'outside')
    with pytest.raises(ValueError):
        mod.backup_notes(root, tmp_path / 'backups')
