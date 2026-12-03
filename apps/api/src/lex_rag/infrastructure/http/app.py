"""
FastAPI Application Entrypoint (`/api/v1/`).
Enforces W3C Trace Correlation, Security Headers, Scoped Idempotency-Key, SSRF Guard,
and RFC 7807 Problem Details error boundaries.
"""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import socket
import tempfile
import urllib.request
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse

from fastapi import FastAPI, File, Header, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from lex_rag.application.ports import (
    DocumentRepositoryPort,
    HybridKnowledgeIndexPort,
    MultimodalModelPort,
    PdfRasterizerPort,
)
from lex_rag.application.use_cases.ingest_document import (
    IngestPdfCommand,
    IngestScannedPdfUseCase,
)
from lex_rag.application.use_cases.query_rag import (
    QueryMultimodalRagUseCase,
    QueryRagCommand,
)
from lex_rag.domain.entities import LegalDocument, generate_uuidv7
from lex_rag.domain.errors import (
    DocumentNotFoundError,
    DomainError,
    IdempotencyConflictError,
    InvalidDocumentError,
    PageOutOfRangeError,
    UnsafeSourceUrlError,
)
from lex_rag.domain.result import Result
from lex_rag.infrastructure.config import AppSettings, load_settings
from lex_rag.infrastructure.http.schemas import (
    ApiEnvelope,
    DocumentSummaryDto,
    IngestJobDto,
    IngestSampleRequest,
    IngestUrlRequest,
    ProblemDetails,
    QueryRequestDto,
    build_meta,
)
from lex_rag.infrastructure.hybrid_index import LightRagHybridIndexAdapter
from lex_rag.infrastructure.json_repository import JsonDocumentRepository
from lex_rag.infrastructure.llm_providers import create_multimodal_provider
from lex_rag.infrastructure.observability import (
    log_event,
    new_span_id,
    new_trace_id,
    span_id_ctx,
    trace_id_ctx,
)
from lex_rag.infrastructure.pdf_rasterizer import PdfiumRasterizerAdapter


class AppContainer:
    def __init__(
        self,
        settings: AppSettings,
        repository: DocumentRepositoryPort,
        rasterizer: PdfRasterizerPort,
        model: MultimodalModelPort,
        index: HybridKnowledgeIndexPort,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.rasterizer = rasterizer
        self.model = model
        self.index = index
        self.ingest_uc = IngestScannedPdfUseCase(repository, rasterizer, model, index)
        self.query_uc = QueryMultimodalRagUseCase(repository, model, index)
        self.jobs: dict[str, IngestJobDto] = {}
        self._bg_tasks: set[asyncio.Task[None]] = set()


def build_default_container(settings: AppSettings | None = None) -> AppContainer:
    cfg = settings or load_settings()
    repo = JsonDocumentRepository(cfg.storage_dir)
    rasterizer = PdfiumRasterizerAdapter(cfg.pages_dir)
    model = create_multimodal_provider(cfg)
    index = LightRagHybridIndexAdapter(cfg.lightrag_dir, repo, model)
    return AppContainer(cfg, repo, rasterizer, model, index)


def _problem_response(err: DomainError) -> JSONResponse:
    tid = trace_id_ctx.get() or new_trace_id()
    body = ProblemDetails(
        type=f"https://light-multimodal-rag.local/errors/{err.code.lower().replace('_', '-')}",
        title=err.title,
        status=err.http_status,
        detail=err.detail,
        code=err.code,
        trace_id=tid,
        timestamp=datetime.now(UTC).isoformat(),
    )
    log_event("WARN", "domain_error", code=err.code, status=err.http_status, detail=err.detail)
    return JSONResponse(
        status_code=err.http_status,
        content=body.model_dump(),
        headers={"X-Trace-Id": tid, "Content-Type": "application/problem+json"},
    )


def _doc_to_summary(doc: LegalDocument) -> DocumentSummaryDto:
    return DocumentSummaryDto(
        doc_id=doc.doc_id,
        filename=doc.filename,
        title=doc.title or doc.filename,
        regulation_type=doc.regulation_type,
        regulation_number=doc.regulation_number,
        regulation_year=doc.regulation_year,
        about=doc.about,
        enacted_date=doc.enacted_date,
        promulgated_date=doc.promulgated_date,
        lembaran_negara=doc.lembaran_negara,
        signatories=doc.signatories,
        status=doc.status.value,
        total_pages=doc.total_pages,
        chunk_count=len(doc.chunks),
        visual_element_count=doc.visual_element_count,
        average_ocr_noise=doc.average_ocr_noise,
        source_url=doc.source_url,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _validate_and_download_pdf_url(
    url: str,
    allowed_hosts: tuple[str, ...],
    max_bytes: int,
) -> Result[tuple[bytes, str], DomainError]:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return Result.fail(UnsafeSourceUrlError("Hanya URL dengan skema HTTPS yang diizinkan."))
    hostname = (parsed.hostname or "").lower()
    if hostname not in allowed_hosts:
        return Result.fail(
            UnsafeSourceUrlError(
                f"Host '{hostname}' tidak berada dalam daftar aman JDIH: {list(allowed_hosts)}."
            )
        )
    try:
        infos = socket.getaddrinfo(hostname, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        return Result.fail(
            UnsafeSourceUrlError(f"Gagal meresolusi DNS host '{hostname}': {exc}")
        )

    for info in infos:
        ip_obj = ipaddress.ip_address(info[4][0])
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
        ):
            return Result.fail(
                UnsafeSourceUrlError("Akses ke alamat IP privat/internal diblokir (SSRF Guard).")
            )

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "LightMultimodalRAG/0.1 (Indonesian Legal RAG)"},
    )
    buf: list[bytes] = []
    total = 0
    with urllib.request.urlopen(req, timeout=45) as resp:
        while True:
            chunk = resp.read(64 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                return Result.fail(
                    InvalidDocumentError("Ukuran PDF melebihi batas maksimum unggahan.")
                )
            buf.append(chunk)
    raw = b"".join(buf)
    if not raw.startswith(b"%PDF-"):
        return Result.fail(InvalidDocumentError("Konten dari URL bukan berkas PDF yang valid."))
    fname = Path(parsed.path).name.replace("%20", "_") or "downloaded_regulation.pdf"
    if not fname.lower().endswith(".pdf"):
        fname += ".pdf"
    return Result.ok((raw, fname))


def create_app(container: AppContainer | None = None) -> FastAPI:
    ctn = container or build_default_container()

    app = FastAPI(
        title="Light Multimodal Legal RAG API",
        version="0.1.0",
        description=(
            "Multimodal Retrieval-Augmented Generation API for Scanned Indonesian Legal PDFs "
            "(Vision + OCR + Lex-Hierarchy + LightRAG Knowledge Graph)."
        ),
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.container = ctn

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(ctn.settings.cors_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Trace-Id", "Idempotent-Replayed"],
    )

    @app.middleware("http")
    async def trace_and_security_middleware(request: Request, call_next):
        incoming_tp = request.headers.get("traceparent", "")
        parts = incoming_tp.split("-")
        tid = parts[1] if len(parts) >= 4 and len(parts[1]) == 32 else new_trace_id()
        sid = new_span_id()
        t_tok = trace_id_ctx.set(tid)
        s_tok = span_id_ctx.set(sid)
        try:
            response: Response = await call_next(request)
            response.headers["X-Trace-Id"] = tid
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            return response
        except Exception as exc:
            log_event("ERROR", "unhandled_system_exception", path=request.url.path, error=str(exc))
            body = ProblemDetails(
                type="https://light-multimodal-rag.local/errors/internal-server-error",
                title="Internal Server Error",
                status=500,
                detail="Terjadi gangguan internal pada layanan. Gunakan trace_id untuk pelacakan log.",
                code="INTERNAL_SERVER_ERROR",
                trace_id=tid,
                timestamp=datetime.now(UTC).isoformat(),
            )
            return JSONResponse(
                status_code=500,
                content=body.model_dump(),
                headers={"X-Trace-Id": tid, "Content-Type": "application/problem+json"},
            )
        finally:
            trace_id_ctx.reset(t_tok)
            span_id_ctx.reset(s_tok)

    @app.get("/livez", tags=["Health"])
    async def liveness_probe() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", tags=["Health"])
    async def readiness_probe() -> dict[str, object]:
        docs = ctn.repository.list_all()
        return {
            "status": "ready",
            "provider": ctn.model.provider_name,
            "provider_configured": ctn.model.is_configured(),
            "llm_model": ctn.model.llm_model_name,
            "vision_model": ctn.model.vision_model_name,
            "embedding_model": ctn.model.embedding_model_name,
            "sample_pdf_cached": ctn.settings.sample_pdf_path.is_file(),
            "indexed_documents": len(docs),
        }

    @app.get("/api/v1/system/config", tags=["System"])
    async def get_system_config() -> ApiEnvelope[dict[str, object]]:
        data: dict[str, object] = {
            "active_provider": ctn.model.provider_name,
            "provider_configured": ctn.model.is_configured(),
            "llm_model": ctn.model.llm_model_name,
            "vision_model": ctn.model.vision_model_name,
            "embedding_model": ctn.model.embedding_model_name,
            "embedding_dim": ctn.model.embedding_dim,
            "supported_providers": [
                {
                    "id": "gemini",
                    "label": "Google Gemini API (Default)",
                    "env_switch": "LLM_PROVIDER=gemini",
                },
                {
                    "id": "local_openai",
                    "label": "Local LiteLLM / vLLM / Ollama",
                    "env_switch": "LLM_PROVIDER=local_openai",
                },
                {
                    "id": "openai",
                    "label": "OpenAI Direct API",
                    "env_switch": "LLM_PROVIDER=openai",
                },
            ],
            "parser_mode": ctn.settings.parser_mode,
            "render_dpi": ctn.settings.render_dpi,
            "sample_pdf_available": ctn.settings.sample_pdf_path.is_file(),
            "sample_pdf_name": ctn.settings.sample_pdf_path.name,
            "allowed_download_hosts": list(ctn.settings.allowed_download_hosts),
        }
        return ApiEnvelope(
            data=data,
            meta=build_meta(ctn.model.provider_name, ctn.model.vision_model_name),
        )

    @app.get("/api/v1/documents", tags=["Documents"])
    async def list_documents() -> ApiEnvelope[list[DocumentSummaryDto]]:
        docs = [_doc_to_summary(d) for d in ctn.repository.list_all()]
        return ApiEnvelope(
            data=docs,
            meta=build_meta(ctn.model.provider_name, ctn.model.llm_model_name),
        )

    @app.get("/api/v1/documents/{doc_id}", tags=["Documents"])
    async def get_document_detail(doc_id: str) -> Response:
        doc = ctn.repository.get_by_id(doc_id)
        if doc is None:
            return _problem_response(DocumentNotFoundError(doc_id))

        pages_payload = []
        for p in doc.pages:
            vis_list = []
            for v in p.visual_elements:
                vis_list.append(
                    {
                        "element_id": v.element_id,
                        "page_number": v.page_number,
                        "category": v.category,
                        "label": v.label,
                        "description": v.description,
                        "extracted_text": v.extracted_text,
                        "bbox": v.bbox.to_dict() if v.bbox else None,
                        "crop_url": (
                            f"/api/v1/documents/{doc.doc_id}/pages/{p.page_number}/crops/{v.element_id}"
                            if v.crop_rel_path
                            else None
                        ),
                        "confidence": v.confidence,
                    }
                )
            pages_payload.append(
                {
                    "page_number": p.page_number,
                    "width_pt": p.width_pt,
                    "height_pt": p.height_pt,
                    "image_url": f"/api/v1/documents/{doc.doc_id}/pages/{p.page_number}/image",
                    "raw_embedded_ocr": p.raw_embedded_ocr,
                    "ocr_noise_score": p.ocr_noise_score,
                    "clean_markdown_text": p.clean_markdown_text,
                    "page_summary": p.page_summary,
                    "extraction_method": p.extraction_method,
                    "detected_pasals": list(p.detected_pasals),
                    "visual_elements": vis_list,
                }
            )

        chunks_payload = [asdict(c) for c in doc.chunks]
        envelope = ApiEnvelope(
            data={
                "summary": _doc_to_summary(doc).model_dump(),
                "pages": pages_payload,
                "chunks": chunks_payload,
            },
            meta=build_meta(ctn.model.provider_name, ctn.model.vision_model_name),
        )
        return JSONResponse(content=envelope.model_dump())

    @app.get("/api/v1/documents/{doc_id}/pages/{page_number}/image", tags=["Documents"])
    async def get_page_image(doc_id: str, page_number: int) -> Response:
        doc = ctn.repository.get_by_id(doc_id)
        if doc is None:
            return _problem_response(DocumentNotFoundError(doc_id))
        matched = next((p for p in doc.pages if p.page_number == page_number), None)
        if matched is None:
            return _problem_response(PageOutOfRangeError(doc_id, page_number, doc.total_pages))
        img_path = ctn.repository.resolve_asset_path(matched.image_rel_path)
        if not img_path.is_file():
            return _problem_response(PageOutOfRangeError(doc_id, page_number, doc.total_pages))
        return FileResponse(img_path, media_type="image/png")

    @app.get(
        "/api/v1/documents/{doc_id}/pages/{page_number}/crops/{element_id}",
        tags=["Documents"],
    )
    async def get_visual_crop_image(
        doc_id: str, page_number: int, element_id: str
    ) -> Response:
        doc = ctn.repository.get_by_id(doc_id)
        if doc is None:
            return _problem_response(DocumentNotFoundError(doc_id))
        matched_page = next((p for p in doc.pages if p.page_number == page_number), None)
        if matched_page is None:
            return _problem_response(PageOutOfRangeError(doc_id, page_number, doc.total_pages))
        vis = next(
            (v for v in matched_page.visual_elements if v.element_id == element_id),
            None,
        )
        if vis is None or not vis.crop_rel_path:
            return _problem_response(
                InvalidDocumentError(f"Visual crop '{element_id}' tidak tersedia.")
            )
        crop_path = ctn.repository.resolve_asset_path(vis.crop_rel_path)
        if not crop_path.is_file():
            return _problem_response(
                InvalidDocumentError(f"Berkas crop '{element_id}' tidak ditemukan.")
            )
        return FileResponse(crop_path, media_type="image/png")

    def _check_idempotency(
        idempotency_key: str | None, scope: str, payload_hash: str
    ) -> tuple[str | None, JSONResponse | None]:
        if not idempotency_key:
            return None, None
        scoped = f"idemp:{scope}:{idempotency_key}"
        existing = ctn.repository.get_idempotency_record(scoped)
        if existing:
            if existing.get("status") == "IN_PROGRESS":
                return scoped, _problem_response(
                    IdempotencyConflictError(
                        "Permintaan dengan Idempotency-Key yang sama masih diproses.", 409
                    )
                )
            if existing.get("payload_hash") != payload_hash:
                return scoped, _problem_response(
                    IdempotencyConflictError(
                        "Idempotency-Key digunakan ulang dengan payload berbeda.", 422
                    )
                )
            cached_body = existing.get("response_body")
            if isinstance(cached_body, dict):
                return scoped, JSONResponse(
                    status_code=200,
                    content=cached_body,
                    headers={"Idempotent-Replayed": "true"},
                )
        ctn.repository.save_idempotency_record(
            scoped, {"status": "IN_PROGRESS", "payload_hash": payload_hash}
        )
        return scoped, None

    def _spawn_async_ingest(
        cmd: IngestPdfCommand,
        cleanup_path: Path | None = None,
    ) -> IngestJobDto:
        now = datetime.now(UTC).isoformat()
        job_id = generate_uuidv7()
        job = IngestJobDto(
            job_id=job_id,
            filename=cmd.filename,
            stage="QUEUED",
            completed_pages=0,
            total_pages=0,
            created_at=now,
            updated_at=now,
        )
        ctn.jobs[job_id] = job

        def _on_progress(stage: str, done: int, total: int) -> None:
            cur = ctn.jobs.get(job_id)
            if cur is not None:
                ctn.jobs[job_id] = cur.model_copy(
                    update={
                        "stage": stage,
                        "completed_pages": done,
                        "total_pages": total,
                        "updated_at": datetime.now(UTC).isoformat(),
                    }
                )

        cmd_with_cb = IngestPdfCommand(
            pdf_path=cmd.pdf_path,
            filename=cmd.filename,
            source_url=cmd.source_url,
            force_reingest=cmd.force_reingest,
            dpi=cmd.dpi,
            max_concurrent_pages=cmd.max_concurrent_pages,
            use_vision_model=cmd.use_vision_model,
            on_progress=_on_progress,
        )

        async def _runner() -> None:
            try:
                res = await ctn.ingest_uc.execute(cmd_with_cb)
                cur = ctn.jobs[job_id]
                if res.is_err:
                    ctn.jobs[job_id] = cur.model_copy(
                        update={
                            "stage": "FAILED",
                            "error": res.error.detail,
                            "updated_at": datetime.now(UTC).isoformat(),
                        }
                    )
                else:
                    ctn.jobs[job_id] = cur.model_copy(
                        update={
                            "stage": "READY",
                            "doc_id": res.value.doc_id,
                            "completed_pages": res.value.total_pages,
                            "total_pages": res.value.total_pages,
                            "updated_at": datetime.now(UTC).isoformat(),
                        }
                    )
            except Exception as exc:
                cur = ctn.jobs[job_id]
                ctn.jobs[job_id] = cur.model_copy(
                    update={
                        "stage": "FAILED",
                        "error": str(exc),
                        "updated_at": datetime.now(UTC).isoformat(),
                    }
                )
            finally:
                if cleanup_path is not None:
                    cleanup_path.unlink(missing_ok=True)

        task = asyncio.create_task(_runner())
        ctn._bg_tasks.add(task)
        task.add_done_callback(ctn._bg_tasks.discard)
        return job

    @app.get("/api/v1/jobs/{job_id}", tags=["Documents"])
    async def get_ingest_job(job_id: str) -> Response:
        job = ctn.jobs.get(job_id)
        if job is None:
            return _problem_response(DocumentNotFoundError(job_id))
        env = ApiEnvelope(
            data=job,
            meta=build_meta(ctn.model.provider_name, ctn.model.vision_model_name),
        )
        return JSONResponse(status_code=200, content=env.model_dump())

    @app.post("/api/v1/documents/ingest-sample", tags=["Documents"])
    async def ingest_sample_pdf(
        body: IngestSampleRequest,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> Response:
        payload_hash = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        scoped_key, early_resp = _check_idempotency(idempotency_key, "ingest-sample", payload_hash)
        if early_resp is not None:
            return early_resp

        sample_path = ctn.settings.sample_pdf_path
        if not sample_path.is_file():
            dl_res = _validate_and_download_pdf_url(
                "https://peraturan.bpk.go.id/Download/262265/Perpres%2076%202013.pdf",
                ctn.settings.allowed_download_hosts,
                ctn.settings.max_upload_mb * 1024 * 1024,
            )
            if dl_res.is_err:
                if scoped_key:
                    ctn.repository.delete_idempotency_record(scoped_key)
                return _problem_response(dl_res.error)
            raw_pdf, _ = dl_res.value
            sample_path.parent.mkdir(parents=True, exist_ok=True)
            sample_path.write_bytes(raw_pdf)

        cmd = IngestPdfCommand(
            pdf_path=sample_path,
            filename=sample_path.name,
            source_url="https://peraturan.bpk.go.id/Download/262265/Perpres%2076%202013.pdf",
            force_reingest=body.force_reingest,
            dpi=ctn.settings.render_dpi,
            max_concurrent_pages=ctn.settings.max_concurrent_pages,
            use_vision_model=body.use_vision_model,
        )
        if body.async_mode:
            job = _spawn_async_ingest(cmd)
            env = ApiEnvelope(
                data=job,
                meta=build_meta(ctn.model.provider_name, ctn.model.vision_model_name),
            ).model_dump()
            if scoped_key:
                ctn.repository.save_idempotency_record(
                    scoped_key,
                    {"status": "COMPLETED", "payload_hash": payload_hash, "response_body": env},
                )
            return JSONResponse(status_code=202, content=env)

        result = await ctn.ingest_uc.execute(cmd)
        if result.is_err:
            if scoped_key:
                ctn.repository.delete_idempotency_record(scoped_key)
            return _problem_response(result.error)

        env = ApiEnvelope(
            data=_doc_to_summary(result.value),
            meta=build_meta(ctn.model.provider_name, ctn.model.vision_model_name),
        ).model_dump()
        if scoped_key:
            ctn.repository.save_idempotency_record(
                scoped_key,
                {"status": "COMPLETED", "payload_hash": payload_hash, "response_body": env},
            )
        return JSONResponse(status_code=200, content=env)

    @app.post("/api/v1/documents/upload", tags=["Documents"])
    async def upload_scanned_pdf(
        file: Annotated[UploadFile, File()],
        use_vision_model: Annotated[bool, Query()] = True,
        force_reingest: Annotated[bool, Query()] = False,
        async_mode: Annotated[bool, Query()] = False,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> Response:
        max_bytes = ctn.settings.max_upload_mb * 1024 * 1024
        raw = await file.read(max_bytes + 1)
        if len(raw) > max_bytes:
            return _problem_response(
                InvalidDocumentError(f"Ukuran berkas melebihi batas {ctn.settings.max_upload_mb} MB.")
            )
        if not raw.startswith(b"%PDF-"):
            return _problem_response(
                InvalidDocumentError("Berkas yang diunggah bukan PDF yang valid (%PDF- header tidak ditemukan).")
            )

        payload_hash = hashlib.sha256(raw).hexdigest()
        scoped_key, early_resp = _check_idempotency(idempotency_key, "upload", payload_hash)
        if early_resp is not None:
            return early_resp

        safe_name = Path(file.filename or "uploaded_law.pdf").name
        uploads_dir = ctn.settings.storage_dir / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        saved_pdf = uploads_dir / f"{payload_hash[:12]}_{safe_name}"
        saved_pdf.write_bytes(raw)

        cmd = IngestPdfCommand(
            pdf_path=saved_pdf,
            filename=safe_name,
            force_reingest=force_reingest,
            dpi=ctn.settings.render_dpi,
            max_concurrent_pages=ctn.settings.max_concurrent_pages,
            use_vision_model=use_vision_model,
        )
        if async_mode:
            job = _spawn_async_ingest(cmd)
            env = ApiEnvelope(
                data=job,
                meta=build_meta(ctn.model.provider_name, ctn.model.vision_model_name),
            ).model_dump()
            if scoped_key:
                ctn.repository.save_idempotency_record(
                    scoped_key,
                    {"status": "COMPLETED", "payload_hash": payload_hash, "response_body": env},
                )
            return JSONResponse(status_code=202, content=env)

        result = await ctn.ingest_uc.execute(cmd)
        if result.is_err:
            if scoped_key:
                ctn.repository.delete_idempotency_record(scoped_key)
            return _problem_response(result.error)

        env = ApiEnvelope(
            data=_doc_to_summary(result.value),
            meta=build_meta(ctn.model.provider_name, ctn.model.vision_model_name),
        ).model_dump()
        if scoped_key:
            ctn.repository.save_idempotency_record(
                scoped_key,
                {"status": "COMPLETED", "payload_hash": payload_hash, "response_body": env},
            )
        return JSONResponse(status_code=200, content=env)

    @app.post("/api/v1/documents/ingest-url", tags=["Documents"])
    async def ingest_from_url(
        body: IngestUrlRequest,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> Response:
        payload_hash = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        scoped_key, early_resp = _check_idempotency(idempotency_key, "ingest-url", payload_hash)
        if early_resp is not None:
            return early_resp

        dl_res = _validate_and_download_pdf_url(
            body.url,
            ctn.settings.allowed_download_hosts,
            ctn.settings.max_upload_mb * 1024 * 1024,
        )
        if dl_res.is_err:
            if scoped_key:
                ctn.repository.delete_idempotency_record(scoped_key)
            return _problem_response(dl_res.error)
        raw_pdf, fname = dl_res.value

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(raw_pdf)
            tmp_path = Path(tmp.name)

        cmd = IngestPdfCommand(
            pdf_path=tmp_path,
            filename=fname,
            source_url=body.url,
            force_reingest=body.force_reingest,
            dpi=ctn.settings.render_dpi,
            max_concurrent_pages=ctn.settings.max_concurrent_pages,
            use_vision_model=body.use_vision_model,
        )
        if body.async_mode:
            job = _spawn_async_ingest(cmd, cleanup_path=tmp_path)
            env = ApiEnvelope(
                data=job,
                meta=build_meta(ctn.model.provider_name, ctn.model.vision_model_name),
            ).model_dump()
            if scoped_key:
                ctn.repository.save_idempotency_record(
                    scoped_key,
                    {"status": "COMPLETED", "payload_hash": payload_hash, "response_body": env},
                )
            return JSONResponse(status_code=202, content=env)

        try:
            result = await ctn.ingest_uc.execute(cmd)
        finally:
            tmp_path.unlink(missing_ok=True)

        if result.is_err:
            if scoped_key:
                ctn.repository.delete_idempotency_record(scoped_key)
            return _problem_response(result.error)

        env = ApiEnvelope(
            data=_doc_to_summary(result.value),
            meta=build_meta(ctn.model.provider_name, ctn.model.vision_model_name),
        ).model_dump()
        if scoped_key:
            ctn.repository.save_idempotency_record(
                scoped_key,
                {"status": "COMPLETED", "payload_hash": payload_hash, "response_body": env},
            )
        return JSONResponse(status_code=200, content=env)

    @app.post("/api/v1/query", tags=["RAG Query"])
    async def query_multimodal_rag(body: QueryRequestDto) -> Response:
        result = await ctn.query_uc.execute(
            QueryRagCommand(
                query=body.query,
                mode=body.mode,
                vlm_enhanced=body.vlm_enhanced,
                top_k=body.top_k,
                doc_id=body.doc_id,
                session_id=body.session_id,
            )
        )
        if result.is_err:
            return _problem_response(result.error)

        out = result.value
        envelope = ApiEnvelope(
            data={
                "session_id": out.session_id,
                "answer": out.answer,
                "mode": out.mode,
                "vlm_enhanced_used": out.vlm_enhanced_used,
                "inspected_pages": out.inspected_pages,
                "citations": [asdict(c) for c in out.citations],
                "graph_context_excerpt": out.graph_context_excerpt,
                "latency_ms": out.latency_ms,
            },
            meta=build_meta(out.provider, out.model),
        )
        return JSONResponse(status_code=200, content=envelope.model_dump())

    @app.get("/api/v1/sessions", tags=["Chat Memory"])
    async def list_chat_sessions(limit: int = Query(default=20, ge=1, le=50)) -> Response:
        sessions = ctn.repository.list_chat_sessions(limit=limit)
        envelope = ApiEnvelope(
            data=sessions,
            meta=build_meta(ctn.model.provider_name, ctn.model.llm_model_name),
        )
        return JSONResponse(status_code=200, content=envelope.model_dump())

    @app.get("/api/v1/sessions/{session_id}", tags=["Chat Memory"])
    async def get_chat_session(session_id: str) -> Response:
        session = ctn.repository.get_chat_session(session_id)
        if session is None:
            return _problem_response(DocumentNotFoundError(session_id))
        envelope = ApiEnvelope(
            data=session,
            meta=build_meta(ctn.model.provider_name, ctn.model.llm_model_name),
        )
        return JSONResponse(status_code=200, content=envelope.model_dump())

    @app.delete("/api/v1/sessions/{session_id}", tags=["Chat Memory"])
    async def delete_chat_session(session_id: str) -> Response:
        deleted = ctn.repository.delete_chat_session(session_id)
        if not deleted:
            return _problem_response(DocumentNotFoundError(session_id))
        envelope = ApiEnvelope(
            data={"deleted": True, "session_id": session_id},
            meta=build_meta(ctn.model.provider_name, ctn.model.llm_model_name),
        )
        return JSONResponse(status_code=200, content=envelope.model_dump())

    @app.get("/api/v1/graph", tags=["Knowledge Graph"])
    async def get_knowledge_graph(limit: int = Query(default=45, ge=10, le=120)) -> Response:
        kg = ctn.index.get_graph_summary(limit_nodes=limit)
        docs = ctn.repository.list_all()

        # Enrich with structural Indonesian legal hierarchy nodes when LightRAG graphml is sparse/empty
        structural_nodes: list[dict[str, object]] = []
        structural_edges: list[dict[str, object]] = []
        for doc in docs[:3]:
            doc_node_id = doc.title or doc.filename
            structural_nodes.append(
                {
                    "id": doc_node_id,
                    "entity_type": "REGULATION",
                    "description": doc.about or f"Dokumen {doc.total_pages} halaman scan",
                    "degree": len(doc.pages),
                }
            )
            for p in doc.pages:
                for pasal in p.detected_pasals[:4]:
                    p_id = f"{pasal} (Hal. {p.page_number})"
                    structural_nodes.append(
                        {
                            "id": p_id,
                            "entity_type": "PASAL",
                            "description": p.page_summary[:180],
                            "degree": 2,
                        }
                    )
                    structural_edges.append(
                        {
                            "source": doc_node_id,
                            "target": p_id,
                            "keywords": "MENGATUR_PASAL",
                            "description": f"Tercantum pada halaman scan {p.page_number}",
                        }
                    )
                for vis in p.visual_elements[:3]:
                    v_id = f"[Visual] {vis.label} (Hal. {p.page_number})"
                    structural_nodes.append(
                        {
                            "id": v_id,
                            "entity_type": vis.category.upper(),
                            "description": vis.description[:180],
                            "degree": 1,
                        }
                    )
                    structural_edges.append(
                        {
                            "source": doc_node_id,
                            "target": v_id,
                            "keywords": "MEMILIKI_BUKTI_VISUAL",
                            "description": vis.label,
                        }
                    )

        envelope = ApiEnvelope(
            data={
                "lightrag_graph": kg,
                "structural_graph": {
                    "nodes": structural_nodes[:limit],
                    "edges": structural_edges[: limit * 2],
                },
            },
            meta=build_meta(ctn.model.provider_name, ctn.model.llm_model_name),
        )
        return JSONResponse(status_code=200, content=envelope.model_dump())

    return app


app = create_app()
