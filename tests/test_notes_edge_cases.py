"""Not deposunun hata sınırları; canlı veri yerine tmp_path kullanır."""
import os
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.storage.notes_store import NoteStorageError, NoteValidationError, NotesStore


def test_unicode_line_separators_rejected_in_single_line_fields(tmp_path):
    store = NotesStore(tmp_path / 'notes')
    for char in ('\x85', '\u2028', '\u2029', '\ud800'):
        with pytest.raises(NoteValidationError):
            store.create_note(title=f'A{char}B')
        with pytest.raises(NoteValidationError):
            store.create_note(title='Valid', tags=[f'A{char}B'])


def test_entry_resolve_error_isolated_in_list(tmp_path, monkeypatch):
    store = NotesStore(tmp_path / 'notes')
    note = store.create_note(title='Not')
    target = store.root / f"{note['id']}.md"
    original = Path.resolve

    def denied(path, *args, **kwargs):
        if path == target:
            raise PermissionError('private path')
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'resolve', denied)
    listing = store.list_notes()
    assert listing['total'] == 0
    assert listing['malformed_count'] == 1
    with pytest.raises(NoteStorageError):
        store.get_note(note['id'])


def test_non_ascii_revision_is_validation_error(tmp_path):
    store = NotesStore(tmp_path / 'notes')
    note = store.create_note(title='Not')
    with pytest.raises(NoteValidationError):
        store.update_note(note['id'], title='Yeni', revision='ğ' * 64)
    with pytest.raises(NoteValidationError):
        store.delete_note(note['id'], revision='ğ' * 64)


def test_invalid_unicode_content_is_validation_error(tmp_path):
    store = NotesStore(tmp_path / 'notes')
    with pytest.raises(NoteValidationError):
        store.create_note(title='Not', content='\ud800')


def test_unreadable_directory_is_storage_error(tmp_path, monkeypatch):
    root = tmp_path / 'notes'
    root.mkdir()
    original = Path.iterdir

    def denied(path):
        if path == root:
            raise PermissionError('private filesystem location')
        return original(path)

    monkeypatch.setattr(Path, 'iterdir', denied)
    with pytest.raises(NoteStorageError):
        NotesStore(root).list_notes()


def test_non_regular_note_is_rejected_without_blocking(tmp_path):
    root = tmp_path / 'notes'
    root.mkdir()
    nid = str(uuid.uuid4())
    os.mkfifo(root / f'{nid}.md')
    # Inspect before opening: reading a FIFO would wait indefinitely.
    with pytest.raises(NoteValidationError):
        NotesStore(root)._safe_note_path(nid)
