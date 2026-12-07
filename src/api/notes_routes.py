"""Notlar sayfası REST API rotaları (/api/v1/notes) — mevcut motor ve rotalardan izole."""
from __future__ import annotations

from typing import Callable, List, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field

from src.storage.notes_store import NotesError, NotesStore

MAX_REQUEST_BYTES = 256 * 1024
_NO_STORE_HEADERS = {"Cache-Control": "no-store"}


class BoundedNotesRoute(APIRoute):
    """İstek boyutunu JSON ayrıştırmadan önce sınırlar ve yanıtlara no-store ekler."""

    def get_route_handler(self) -> Callable:
        original_route_handler = super().get_route_handler()

        async def custom_route_handler(request: Request) -> Response:
            raw_cl = request.headers.get("content-length")
            if raw_cl is not None:
                try:
                    cl = int(raw_cl)
                except ValueError:
                    return JSONResponse(
                        {"detail": "Geçersiz Content-Length başlığı.", "code": "INVALID_CONTENT_LENGTH"},
                        status_code=400,
                        headers=_NO_STORE_HEADERS,
                    )
                if cl < 0:
                    return JSONResponse(
                        {"detail": "Geçersiz Content-Length başlığı.", "code": "INVALID_CONTENT_LENGTH"},
                        status_code=400,
                        headers=_NO_STORE_HEADERS,
                    )
                if cl > MAX_REQUEST_BYTES:
                    return JSONResponse(
                        {"detail": "İstek boyutu sınırı aşıldı.", "code": "PAYLOAD_TOO_LARGE"},
                        status_code=413,
                        headers=_NO_STORE_HEADERS,
                    )

            if request.method in ("POST", "PUT", "PATCH", "DELETE") and not hasattr(request, "_body"):
                chunks: List[bytes] = []
                total = 0
                async for chunk in request.stream():
                    total += len(chunk)
                    if total > MAX_REQUEST_BYTES:
                        return JSONResponse(
                            {"detail": "İstek boyutu sınırı aşıldı.", "code": "PAYLOAD_TOO_LARGE"},
                            status_code=413,
                            headers=_NO_STORE_HEADERS,
                        )
                    chunks.append(chunk)
                request._body = b"".join(chunks)

            try:
                response = await original_route_handler(request)
            except NotesError as exc:
                return JSONResponse(
                    {"detail": exc.detail, "code": exc.code},
                    status_code=exc.status_code,
                    headers=_NO_STORE_HEADERS,
                )
            except HTTPException as exc:
                return JSONResponse(
                    {"detail": exc.detail},
                    status_code=exc.status_code,
                    headers=_NO_STORE_HEADERS,
                )
            except RequestValidationError as exc:
                response = await request_validation_exception_handler(request, exc)

            response.headers["Cache-Control"] = "no-store"
            return response

        return custom_route_handler


notes_router = APIRouter(
    prefix="/api/v1/notes",
    tags=["notes"],
    route_class=BoundedNotesRoute,
)


class NoteCreateBody(BaseModel):
    title: str
    tags: List[str] = Field(default_factory=list)
    content: str = Field(default="")


class NoteUpdateBody(BaseModel):
    title: str
    tags: List[str] = Field(default_factory=list)
    content: str = Field(default="")
    revision: str = Field(..., min_length=1, max_length=128)


class NoteDeleteBody(BaseModel):
    revision: str = Field(..., min_length=1, max_length=128)


class NoteSummaryResponse(BaseModel):
    id: str
    title: str
    tags: List[str]
    created_at: str
    updated_at: str
    revision: str


class NoteDetailResponse(NoteSummaryResponse):
    content: str


class MalformedNoteInfo(BaseModel):
    name: str
    code: str


class NotesListResponse(BaseModel):
    items: List[NoteSummaryResponse]
    total: int
    offset: int
    limit: int
    has_more: bool
    available_tags: List[str]
    malformed_count: int
    malformed: List[MalformedNoteInfo]


def get_notes_store() -> NotesStore:
    return NotesStore()


@notes_router.get("", response_model=NotesListResponse)
def list_notes(
    q: Optional[str] = Query(None, max_length=200),
    tag: Optional[str] = Query(None, max_length=64),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    return get_notes_store().list_notes(q=q, tag=tag, offset=offset, limit=limit)


@notes_router.get("/{note_id}", response_model=NoteDetailResponse)
def get_note(note_id: UUID):
    return get_notes_store().get_note(str(note_id))


@notes_router.post("", response_model=NoteDetailResponse, status_code=201)
def create_note(body: NoteCreateBody):
    return get_notes_store().create_note(
        title=body.title,
        tags=body.tags,
        content=body.content,
    )


@notes_router.put("/{note_id}", response_model=NoteDetailResponse)
def update_note(note_id: UUID, body: NoteUpdateBody):
    return get_notes_store().update_note(
        str(note_id),
        title=body.title,
        tags=body.tags,
        content=body.content,
        revision=body.revision,
    )


@notes_router.delete("/{note_id}", status_code=204)
def delete_note(note_id: UUID, body: NoteDeleteBody):
    get_notes_store().delete_note(str(note_id), revision=body.revision)
    return Response(status_code=204, headers=_NO_STORE_HEADERS)
