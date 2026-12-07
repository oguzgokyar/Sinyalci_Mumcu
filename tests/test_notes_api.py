"""TDD testleri: Notlar REST API, boyut koruması ve AuthGate/izin entegrasyonu."""
from __future__ import annotations

import asyncio
import json
import os
import uuid
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from src.security import permissions as perm

ADMIN_PW = "AdminSifre12345"
EXPERT_PW = "UzmanSifre12345"


@pytest.fixture
def notes_client(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_AUTH_MODE", "off")
    monkeypatch.setenv("SINYALCI_NOTES_DIR", str(tmp_path / "notes"))
    from src.api.main import create_app

    return TestClient(create_app()), tmp_path / "notes"


@pytest.fixture
def auth_env(tmp_path, monkeypatch):
    monkeypatch.setenv("SINYALCI_AUTH_MODE", "on")
    monkeypatch.setenv("SINYALCI_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("SINYALCI_SESSION_SECRET", "t" * 64)
    monkeypatch.setenv("SINYALCI_NOTES_DIR", str(tmp_path / "notes"))
    import src.security.users as users_mod

    monkeypatch.setattr(users_mod, "_STORE", None)
    import src.security.gate as gate_mod

    gate_mod._rate.clear()
    store = users_mod.get_store()
    admin = store.create_user("admin", ADMIN_PW, role="admin", display_name="Admin")
    expert = store.create_user(
        "uzman1",
        EXPERT_PW,
        role="expert",
        display_name="Uzman",
        pages=["cockpit", "signals"],
    )
    from src.api.main import create_app

    return TestClient(create_app()), store, admin, expert, tmp_path / "notes"


def _login(client: TestClient, username: str, password: str):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def test_notes_crud_and_file_readback(notes_client):
    client, notes_dir = notes_client

    # Create (201)
    r_create = client.post(
        "/api/v1/notes",
        json={"title": "Altın Setup", "tags": ["XAUUSD", "smc", "SMC"], "content": "# Başlık\nGövde"},
    )
    assert r_create.status_code == 201
    assert r_create.headers.get("cache-control") == "no-store"
    created = r_create.json()
    nid = created["id"]
    assert created["tags"] == ["XAUUSD", "smc"]
    assert (notes_dir / f"{nid}.md").exists()

    # List (no body content leaked)
    r_list = client.get("/api/v1/notes")
    assert r_list.status_code == 200
    assert r_list.headers.get("cache-control") == "no-store"
    listed = r_list.json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == nid
    assert "content" not in listed["items"][0]

    # Detail
    r_get = client.get(f"/api/v1/notes/{nid}")
    assert r_get.status_code == 200
    assert r_get.headers.get("cache-control") == "no-store"
    assert r_get.json()["content"] == "# Başlık\nGövde"

    # Update (200)
    r_put = client.put(
        f"/api/v1/notes/{nid}",
        json={
            "title": "Altın Setup Güncel",
            "tags": ["XAUUSD", "H1"],
            "content": "# Güncel\nDetay",
            "revision": created["revision"],
        },
    )
    assert r_put.status_code == 200
    assert r_put.headers.get("cache-control") == "no-store"
    updated = r_put.json()
    assert updated["revision"] != created["revision"]
    assert "Altın Setup Güncel" in (notes_dir / f"{nid}.md").read_text(encoding="utf-8")

    # Delete (204 -> trash)
    r_del = client.request(
        "DELETE",
        f"/api/v1/notes/{nid}",
        json={"revision": updated["revision"]},
    )
    assert r_del.status_code == 204
    assert r_del.headers.get("cache-control") == "no-store"
    assert not (notes_dir / f"{nid}.md").exists()
    assert len(list((notes_dir / ".trash").glob(f"{nid}--*.md"))) == 1
    assert client.get(f"/api/v1/notes/{nid}").status_code == 404


def test_notes_list_pagination_and_filters(notes_client):
    client, _ = notes_client
    for idx, (title, tags) in enumerate(
        [("Bir", ["EURUSD"]), ("İki Not", ["SMC", "XAUUSD"]), ("Üç Not", ["smc"])]
    ):
        r = client.post("/api/v1/notes", json={"title": title, "tags": tags, "content": f"body {idx}"})
        assert r.status_code == 201

    p1 = client.get("/api/v1/notes?offset=0&limit=2").json()
    assert p1["total"] == 3
    assert p1["has_more"] is True
    assert len(p1["items"]) == 2
    assert set(p1["available_tags"]) == {"EURUSD", "smc", "XAUUSD"}

    p2 = client.get("/api/v1/notes?offset=2&limit=2").json()
    assert p2["total"] == 3
    assert p2["has_more"] is False
    assert len(p2["items"]) == 1

    filtered = client.get("/api/v1/notes?q=not&tag=SMC").json()
    assert filtered["total"] == 2


def test_notes_error_codes_and_no_path_leak(notes_client, monkeypatch):
    client, notes_dir = notes_client
    missing_id = str(uuid.uuid4())

    # 404 on missing note; PUT must NOT auto-create
    assert client.get(f"/api/v1/notes/{missing_id}").status_code == 404
    assert (
        client.put(
            f"/api/v1/notes/{missing_id}",
            json={"title": "X", "tags": [], "content": "Y", "revision": "a" * 64},
        ).status_code
        == 404
    )
    assert not (notes_dir / f"{missing_id}.md").exists()
    assert (
        client.request("DELETE", f"/api/v1/notes/{missing_id}", json={"revision": "a" * 64}).status_code
        == 404
    )

    # 422 on invalid UUID / fields / >200 KiB content
    assert client.get("/api/v1/notes/not-a-uuid").status_code == 422
    assert client.get("/api/v1/notes/..%2Fsecret").status_code in (404, 422)
    assert client.post("/api/v1/notes", json={"title": "   ", "tags": [], "content": "x"}).status_code == 422
    assert (
        client.post(
            "/api/v1/notes",
            json={"title": "Büyük", "tags": [], "content": "a" * (200 * 1024 + 1)},
        ).status_code
        == 422
    )

    # 409 NOTE_CONFLICT on stale revision
    created = client.post("/api/v1/notes", json={"title": "V1", "tags": [], "content": "v1"}).json()
    v2 = client.put(
        f"/api/v1/notes/{created['id']}",
        json={"title": "V2", "tags": [], "content": "v2", "revision": created["revision"]},
    ).json()
    r_conflict = client.put(
        f"/api/v1/notes/{created['id']}",
        json={"title": "Stale", "tags": [], "content": "s", "revision": created["revision"]},
    )
    assert r_conflict.status_code == 409
    assert r_conflict.json()["code"] == "NOTE_CONFLICT"
    assert r_conflict.headers.get("cache-control") == "no-store"

    # 503 on storage write failure without leaking filesystem path
    def fail_replace(src, dst):
        raise OSError("io error")

    monkeypatch.setattr(os, "replace", fail_replace)
    r_503 = client.put(
        f"/api/v1/notes/{created['id']}",
        json={"title": "V3", "tags": [], "content": "v3", "revision": v2["revision"]},
    )
    assert r_503.status_code == 503
    assert str(notes_dir) not in r_503.text


def test_oversized_request_rejected_before_json_parse(notes_client, monkeypatch):
    client, _ = notes_client

    # Malformed JSON larger than 256 KiB -> must return 413 BEFORE json parsing (not 422!)
    bad_huge_payload = b'{"title": "' + b"x" * (300 * 1024)  # unclosed JSON!
    r_cl = client.post(
        "/api/v1/notes",
        content=bad_huge_payload,
        headers={"content-type": "application/json"},
    )
    assert r_cl.status_code == 413
    assert r_cl.headers.get("cache-control") == "no-store"

    # Chunked request without Content-Length exceeding 256 KiB stops before full body/JSON parse
    from src.api.main import create_app

    app = create_app()
    chunks_yielded = 0

    async def run_chunked():
        async def gen():
            nonlocal chunks_yielded
            yield b'{"title": "big", "content": "'
            for _ in range(20):
                chunks_yielded += 1
                yield b"a" * (32 * 1024)
            yield b'"}'

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
            return await ac.post(
                "/api/v1/notes",
                content=gen(),
                headers={"content-type": "application/json"},
            )

    resp = asyncio.run(run_chunked())
    assert resp.status_code == 413
    assert resp.headers.get("cache-control") == "no-store"
    # Stopped streaming once 256 KiB was exceeded instead of buffering all 640 KiB
    assert chunks_yielded < 20


def test_notes_auth_unauthenticated_and_permissions(auth_env):
    client, store, _, expert, notes_dir = auth_env
    nid = str(uuid.uuid4())

    # 1. Unauthenticated -> 401
    assert client.get("/api/v1/notes").status_code == 401
    assert client.get(f"/api/v1/notes/{nid}").status_code == 401
    assert client.post("/api/v1/notes", json={"title": "X", "tags": [], "content": "Y"}).status_code == 401
    assert client.put(f"/api/v1/notes/{nid}", json={"title": "X", "tags": [], "content": "Y", "revision": "a"}).status_code == 401
    assert client.request("DELETE", f"/api/v1/notes/{nid}", json={"revision": "a"}).status_code == 401

    # 2. Admin creates a note
    admin_client = TestClient(client.app)
    assert _login(admin_client, "admin", ADMIN_PW).status_code == 200
    created = admin_client.post(
        "/api/v1/notes",
        json={"title": "Gizli Strateji Notu", "tags": ["SMC"], "content": "gizli içerik"},
    ).json()

    # 3. Expert WITHOUT notes permission -> 403 on all GET and mutations
    expert_client = TestClient(client.app)
    assert _login(expert_client, "uzman1", EXPERT_PW).status_code == 200
    assert expert_client.get("/api/v1/notes").status_code == 403
    assert expert_client.get(f"/api/v1/notes/{created['id']}").status_code == 403
    assert expert_client.post("/api/v1/notes", json={"title": "X", "tags": [], "content": "Y"}).status_code == 403

    # 4. Admin grants "notes" page to expert -> expert can read, still CANNOT write
    assert perm.PAGES["notes"]["sensitive"] is True
    r_grant = admin_client.put(
        f"/api/v1/admin/users/{expert['id']}",
        json={"pages": ["cockpit", "notes"]},
    )
    assert r_grant.status_code == 200 and r_grant.json()["user"]["pages"] == ["cockpit", "notes"]
    store._user_cache.clear()

    r_ex_list = expert_client.get("/api/v1/notes")
    assert r_ex_list.status_code == 200
    assert r_ex_list.json()["total"] == 1
    r_ex_get = expert_client.get(f"/api/v1/notes/{created['id']}")
    assert r_ex_get.status_code == 200
    assert r_ex_get.json()["content"] == "gizli içerik"

    # Expert writes remain strictly 403
    assert expert_client.post("/api/v1/notes", json={"title": "X", "tags": [], "content": "Y"}).status_code == 403
    assert (
        expert_client.put(
            f"/api/v1/notes/{created['id']}",
            json={"title": "Hack", "tags": [], "content": "H", "revision": created["revision"]},
        ).status_code
        == 403
    )
    assert (
        expert_client.request(
            "DELETE",
            f"/api/v1/notes/{created['id']}",
            json={"revision": created["revision"]},
        ).status_code
        == 403
    )

    # 5. Static URL cannot serve notes files
    assert admin_client.get(f"/static/notes/{created['id']}.md").status_code == 404
    assert admin_client.get(f"/static/../data/notes/{created['id']}.md").status_code == 404

    # 6. Admin can update and delete
    r_up = admin_client.put(
        f"/api/v1/notes/{created['id']}",
        json={"title": "Admin Güncelledi", "tags": ["SMC"], "content": "yeni", "revision": created["revision"]},
    )
    assert r_up.status_code == 200
    r_del = admin_client.request(
        "DELETE",
        f"/api/v1/notes/{created['id']}",
        json={"revision": r_up.json()["revision"]},
    )
    assert r_del.status_code == 204
    assert not (notes_dir / f"{created['id']}.md").exists()
