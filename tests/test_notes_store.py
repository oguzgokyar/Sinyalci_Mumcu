"""TDD testleri: Markdown not deposu (Slice 1: izolasyon, temel CRUD, şema ve sınırlar)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
import stat
import threading
import uuid
from pathlib import Path

import pytest
import yaml

from src.storage.notes_store import (
    MAX_CONTENT_BYTES,
    MAX_TAGS,
    MAX_TITLE_LEN,
    NoteConflictError,
    NoteMalformedError,
    NoteNotFoundError,
    NoteStorageError,
    NoteValidationError,
    NotesStore,
)


def test_notes_root_is_isolated():
    store = NotesStore()
    live_dir = Path(__file__).resolve().parents[1] / "data" / "notes"
    assert store.root.resolve() != live_dir.resolve()
    assert str(store.root).startswith(os.environ["SINYALCI_TEST_TMP"])


def test_list_does_not_create_missing_directory(tmp_path):
    notes_dir = tmp_path / "nonexistent_notes"
    store = NotesStore(notes_dir)
    res = store.list_notes()
    assert res["items"] == []
    assert res["total"] == 0
    assert res["has_more"] is False
    assert res["available_tags"] == []
    assert not notes_dir.exists()


def test_create_persists_utf8_markdown(tmp_path):
    store = NotesStore(tmp_path / "notes")
    body = "# Altın Gözlemleri\n\n---\n\n- Likidite süpürmesi sonrası kapanış: €/$ 1.0850\n  girintili satır\n"
    created = store.create_note(
        title="  Altın işlem gözlemleri  ",
        tags=["SMC", "XAUUSD"],
        content=body,
    )

    note_id = created["id"]
    md_path = tmp_path / "notes" / f"{note_id}.md"
    assert md_path.exists()
    raw = md_path.read_text(encoding="utf-8")
    assert raw.startswith("---\n")
    # Body including horizontal rule '---' and trailing newline preserved losslessly
    fetched = store.get_note(note_id)
    assert fetched["id"] == note_id
    assert fetched["title"] == "Altın işlem gözlemleri"
    assert fetched["tags"] == ["SMC", "XAUUSD"]
    assert fetched["content"] == body
    assert fetched["revision"] == created["revision"]
    assert len(fetched["revision"]) == 64

    # Check YAML metadata structure directly
    lines = raw.splitlines(keepends=True)
    end_idx = next(i for i in range(1, len(lines)) if lines[i].rstrip("\r\n") == "---")
    meta = yaml.safe_load("".join(lines[1:end_idx]))
    assert meta["id"] == note_id
    assert meta["title"] == "Altın işlem gözlemleri"
    assert meta["tags"] == ["SMC", "XAUUSD"]
    assert meta["created_at"] == created["created_at"]
    assert meta["updated_at"] == created["updated_at"]


def test_rename_preserves_id_and_filename(tmp_path):
    store = NotesStore(tmp_path / "notes")
    created = store.create_note(title="İlk Başlık", tags=["EURUSD"], content="ilk içerik")
    note_id = created["id"]
    orig_created_at = created["created_at"]

    updated = store.update_note(
        note_id=note_id,
        title="Güncel Başlık",
        tags=["EURUSD", "H1"],
        content="güncel içerik",
        revision=created["revision"],
    )

    assert updated["id"] == note_id
    assert updated["created_at"] == orig_created_at
    assert updated["title"] == "Güncel Başlık"
    assert updated["tags"] == ["EURUSD", "H1"]
    assert updated["content"] == "güncel içerik"
    assert updated["revision"] != created["revision"]
    md_files = list((tmp_path / "notes").glob("*.md"))
    assert md_files == [tmp_path / "notes" / f"{note_id}.md"]


def test_tags_normalized_without_duplicates(tmp_path):
    store = NotesStore(tmp_path / "notes")
    # Decomposed Unicode 'I\u0307' vs composed '\u0130', whitespace, empty, case duplicates
    created = store.create_note(
        title="Etiket Testi",
        tags=["  SMC  ", "", "   ", "smc", "XauUsd", "XAUUSD", "i\u0307stanbul", "\u0130stanbul"],
        content="gövde",
    )
    # First entered trimmed form preserved; duplicates collapsed by Unicode norm + casefold
    assert created["tags"][:2] == ["SMC", "XauUsd"]
    assert len(created["tags"]) == 3

    # Over max 20 unique tags -> error
    with pytest.raises(NoteValidationError):
        store.create_note(
            title="Çok etiket",
            tags=[f"tag{i}" for i in range(MAX_TAGS + 1)],
            content="x",
        )

    # Tag > 40 chars -> error
    with pytest.raises(NoteValidationError):
        store.create_note(
            title="Uzun etiket",
            tags=["x" * 41],
            content="x",
        )


def test_title_and_content_limits(tmp_path):
    store = NotesStore(tmp_path / "notes")

    with pytest.raises(NoteValidationError):
        store.create_note(title="   ", tags=[], content="abc")

    with pytest.raises(NoteValidationError):
        store.create_note(title="a" * (MAX_TITLE_LEN + 1), tags=[], content="abc")

    # Multibyte UTF-8 exceeding 200 KiB bytes even if char count < 200*1024
    heavy_utf8 = "ğ" * (MAX_CONTENT_BYTES // 2 + 1)
    assert len(heavy_utf8.encode("utf-8")) > MAX_CONTENT_BYTES
    with pytest.raises(NoteValidationError):
        store.create_note(title="Sınır", tags=[], content=heavy_utf8)

    # Exactly 200 KiB UTF-8 succeeds
    exact = "a" * MAX_CONTENT_BYTES
    ok = store.create_note(title="Tam Sınır", tags=[], content=exact)
    assert len(store.get_note(ok["id"])["content"].encode("utf-8")) == MAX_CONTENT_BYTES


def test_list_sorting_pagination_and_filtering(tmp_path):
    store = NotesStore(tmp_path / "notes")
    n1 = store.create_note(title="EURUSD Kurulumu", tags=["EURUSD", "SMC"], content="gizli gövde 1")
    n2 = store.create_note(title="Altın Analizi", tags=["XAUUSD"], content="gizli gövde 2")
    n3 = store.create_note(title="NAS100 Notu", tags=["smc", "NAS100"], content="gizli gövde 3")

    # Update n1 so it becomes newest
    n1_u = store.update_note(
        n1["id"], title="EURUSD Kurulumu", tags=["EURUSD", "SMC"], content="yeni gövde 1", revision=n1["revision"]
    )

    page1 = store.list_notes(offset=0, limit=2)
    assert page1["total"] == 3
    assert page1["has_more"] is True
    assert [it["id"] for it in page1["items"]] == [n1_u["id"], n3["id"]]
    assert all("content" not in it for it in page1["items"])
    assert set(page1["available_tags"]) == {"EURUSD", "SMC", "XAUUSD", "NAS100"}

    page2 = store.list_notes(offset=2, limit=2)
    assert page2["total"] == 3
    assert page2["has_more"] is False
    assert [it["id"] for it in page2["items"]] == [n2["id"]]

    # Filter by q (case-insensitive substring on title) and normalized tag
    filtered = store.list_notes(q="kurulum", tag="smc")
    assert filtered["total"] == 1
    assert filtered["items"][0]["id"] == n1_u["id"]

    # Missing note raises NoteNotFoundError
    with pytest.raises(NoteNotFoundError):
        store.get_note("00000000-0000-4000-8000-000000000000")


def test_traversal_and_symlink_rejected(tmp_path):
    notes_dir = tmp_path / "notes"
    outside = tmp_path / "secret.md"
    outside.write_text("---\nid: '00000000-0000-4000-8000-000000000001'\ntitle: Secret\n---\nSECRET_BODY", encoding="utf-8")

    store = NotesStore(notes_dir)
    valid = store.create_note(title="Normal Not", tags=[], content="normal")

    # Path traversal / non-UUID IDs rejected
    for bad_id in ("../secret", "..\\secret", "not-a-uuid", f"{valid['id']}/../x", "{00000000-0000-4000-8000-000000000001}"):
        with pytest.raises(NoteValidationError):
            store.get_note(bad_id)
        with pytest.raises(NoteValidationError):
            store.update_note(bad_id, title="x", tags=[], content="y", revision=valid["revision"])
        with pytest.raises(NoteValidationError):
            store.delete_note(bad_id, revision=valid["revision"])

    # Symlinked note file inside notes_dir rejected on list, get, update, delete
    sym_id = str(uuid.uuid4())
    sym_path = notes_dir / f"{sym_id}.md"
    sym_path.symlink_to(outside)
    listed = store.list_notes()
    assert [it["id"] for it in listed["items"]] == [valid["id"]]
    assert any(m["name"] == f"{sym_id}.md" for m in listed["malformed"])
    with pytest.raises(NoteValidationError):
        store.get_note(sym_id)
    with pytest.raises(NoteValidationError):
        store.update_note(sym_id, title="x", tags=[], content="y", revision="0" * 64)
    with pytest.raises(NoteValidationError):
        store.delete_note(sym_id, revision="0" * 64)

    # Symlinked .trash rejected on delete
    outside_trash = tmp_path / "outside_trash"
    outside_trash.mkdir()
    (notes_dir / ".trash").symlink_to(outside_trash)
    with pytest.raises(NoteValidationError):
        store.delete_note(valid["id"], revision=valid["revision"])
    assert (notes_dir / f"{valid['id']}.md").exists()


def test_malformed_file_does_not_break_list(tmp_path):
    notes_dir = tmp_path / "notes"
    store = NotesStore(notes_dir)
    good = store.create_note(title="Sağlam Not", tags=["SMC"], content="sağlam gövde")

    # 1. Broken YAML frontmatter
    bad1_id = str(uuid.uuid4())
    bad1 = notes_dir / f"{bad1_id}.md"
    bad1_text = "---\nid: \"" + bad1_id + "\"\ntitle: [bozuk\n---\nGIZLI_ICERIK_1"
    bad1.write_text(bad1_text, encoding="utf-8")

    # 2. Mismatched ID in frontmatter
    bad2_id = str(uuid.uuid4())
    bad2 = notes_dir / f"{bad2_id}.md"
    bad2.write_text(
        f"---\nid: \"{uuid.uuid4()}\"\ntitle: \"Sahte\"\ncreated_at: \"{good['created_at']}\"\nupdated_at: \"{good['updated_at']}\"\n---\nGIZLI_2",
        encoding="utf-8",
    )

    # 3. Invalid UTF-8 bytes
    bad3_id = str(uuid.uuid4())
    bad3 = notes_dir / f"{bad3_id}.md"
    bad3.write_bytes(b"\xff\xfe\x00\x80")

    # 4. Random un-frontmattered markdown file (must stay untouched)
    random_md = notes_dir / "random_note.md"
    random_md.write_text("# Sadece Başlık\nİçerik", encoding="utf-8")

    res = store.list_notes()
    assert res["total"] == 1
    assert [it["id"] for it in res["items"]] == [good["id"]]
    assert res["malformed_count"] == 4
    serialized_diag = str(res["malformed"])
    # No absolute filesystem path or note body content leaked
    assert str(tmp_path) not in serialized_diag
    assert "GIZLI_ICERIK_1" not in serialized_diag
    assert "GIZLI_2" not in serialized_diag

    # Files preserved intact
    assert bad1.read_text(encoding="utf-8") == bad1_text
    assert random_md.read_text(encoding="utf-8") == "# Sadece Başlık\nİçerik"

    # Direct open of malformed UUID file raises structured NoteMalformedError
    with pytest.raises(NoteMalformedError):
        store.get_note(bad1_id)
    with pytest.raises(NoteMalformedError):
        store.get_note(bad2_id)
    with pytest.raises(NoteMalformedError):
        store.get_note(bad3_id)


def test_failed_replace_preserves_original(tmp_path, monkeypatch):
    notes_dir = tmp_path / "notes"
    store = NotesStore(notes_dir)
    created = store.create_note(title="Orijinal", tags=["XAUUSD"], content="orijinal içerik")
    note_path = notes_dir / f"{created['id']}.md"
    # Check restricted file permissions (no group/other access)
    mode = stat.S_IMODE(note_path.stat().st_mode)
    assert mode & (stat.S_IRWXG | stat.S_IRWXO) == 0

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(NoteStorageError) as exc_info:
        store.update_note(
            created["id"],
            title="Yeni",
            tags=[],
            content="yeni içerik",
            revision=created["revision"],
        )
    # Error detail must not leak raw absolute path
    assert str(tmp_path) not in exc_info.value.detail

    # Original preserved and no leftover temp files
    fetched = store.get_note(created["id"])
    assert fetched["title"] == "Orijinal"
    assert fetched["content"] == "orijinal içerik"
    assert [p.name for p in notes_dir.iterdir() if p.name.startswith(".tmp")] == []


def test_stale_revision_cannot_update_or_delete(tmp_path):
    store = NotesStore(tmp_path / "notes")
    created = store.create_note(title="V1", tags=["EURUSD"], content="v1")
    v2 = store.update_note(
        created["id"],
        title="V2",
        tags=["EURUSD"],
        content="v2",
        revision=created["revision"],
    )

    with pytest.raises(NoteConflictError) as exc_u:
        store.update_note(
            created["id"],
            title="Stale",
            tags=[],
            content="stale",
            revision=created["revision"],
        )
    assert exc_u.value.code == "NOTE_CONFLICT"

    with pytest.raises(NoteConflictError) as exc_d:
        store.delete_note(created["id"], revision=created["revision"])
    assert exc_d.value.code == "NOTE_CONFLICT"

    # Current note intact
    cur = store.get_note(created["id"])
    assert cur["revision"] == v2["revision"]
    assert cur["content"] == "v2"

    # Non-existent note cannot be auto-created via update_note
    with pytest.raises(NoteNotFoundError):
        store.update_note(
            str(uuid.uuid4()),
            title="Yok",
            tags=[],
            content="yok",
            revision="a" * 64,
        )


def test_concurrent_updates_only_one_succeeds(tmp_path):
    store = NotesStore(tmp_path / "notes")
    created = store.create_note(title="Ortak", tags=["SMC"], content="başlangıç")
    barrier = threading.Barrier(2)

    def worker(idx: int):
        barrier.wait(timeout=5)
        return store.update_note(
            created["id"],
            title=f"Yazar {idx}",
            tags=["SMC"],
            content=f"içerik {idx}",
            revision=created["revision"],
        )

    outcomes = []
    errors = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(worker, 1), pool.submit(worker, 2)]
        for fut in futs:
            try:
                outcomes.append(fut.result())
            except NoteConflictError as exc:
                errors.append(exc)

    assert len(outcomes) == 1
    assert len(errors) == 1
    final = store.get_note(created["id"])
    assert final["revision"] == outcomes[0]["revision"]


def test_delete_moves_file_out_of_active_list(tmp_path):
    notes_dir = tmp_path / "notes"
    store = NotesStore(notes_dir)
    created = store.create_note(title="Silinecek", tags=["NAS100"], content="çöp içeriği")
    active_path = notes_dir / f"{created['id']}.md"
    raw_before = active_path.read_bytes()

    store.delete_note(created["id"], revision=created["revision"])

    assert not active_path.exists()
    assert store.list_notes()["total"] == 0
    with pytest.raises(NoteNotFoundError):
        store.get_note(created["id"])

    trash_files = list((notes_dir / ".trash").glob(f"{created['id']}--*.md"))
    assert len(trash_files) == 1
    assert trash_files[0].read_bytes() == raw_before


def test_external_valid_markdown_with_unquoted_dates_supported(tmp_path):
    notes_dir = tmp_path / "notes"
    notes_dir.mkdir(parents=True)
    nid = str(uuid.uuid4())
    (notes_dir / f"{nid}.md").write_text(
        f"---\nid: {nid}\ntitle: Harici Not\ntags: [SMC, XAUUSD]\n"
        f"created_at: 2026-12-07T10:00:00Z\nupdated_at: 2026-12-07T11:30:00+00:00\n---\n"
        f"# Harici Başlık\n\nGövde\n",
        encoding="utf-8",
    )
    store = NotesStore(notes_dir)
    res = store.list_notes()
    assert res["total"] == 1
    assert res["items"][0]["id"] == nid
    detail = store.get_note(nid)
    assert detail["content"] == "# Harici Başlık\n\nGövde\n"
