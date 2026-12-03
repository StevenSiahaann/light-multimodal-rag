"""Contract-First OpenAPI 3.1 DTOs, Standard { data, meta } Envelopes, & RFC 7807 Problem Details."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from lex_rag.infrastructure.observability import trace_id_ctx


class ResponseMeta(BaseModel):
    trace_id: str
    timestamp: str
    provider: str | None = None
    model: str | None = None


class ApiEnvelope[T](BaseModel):
    data: T
    meta: ResponseMeta


class ProblemDetails(BaseModel):
    """RFC 7807 Standard Problem Details Error Contract."""

    type: str
    title: str
    status: int
    detail: str
    code: str
    trace_id: str
    timestamp: str


def build_meta(provider: str | None = None, model: str | None = None) -> ResponseMeta:
    return ResponseMeta(
        trace_id=trace_id_ctx.get() or "no-trace",
        timestamp=datetime.now(UTC).isoformat(),
        provider=provider,
        model=model,
    )


class IngestSampleRequest(BaseModel):
    force_reingest: bool = False
    use_vision_model: bool = True
    async_mode: bool = False


class IngestUrlRequest(BaseModel):
    url: str = Field(..., min_length=12, max_length=1024)
    force_reingest: bool = False
    use_vision_model: bool = True
    async_mode: bool = False


class IngestJobDto(BaseModel):
    job_id: str
    filename: str
    stage: str
    completed_pages: int
    total_pages: int
    doc_id: str | None = None
    error: str | None = None
    created_at: str
    updated_at: str


class QueryRequestDto(BaseModel):
    query: str = Field(..., min_length=3, max_length=2000)
    mode: Literal["hybrid", "local", "global", "naive"] = "hybrid"
    vlm_enhanced: bool = True
    top_k: int = Field(default=6, ge=1, le=12)
    doc_id: str | None = None
    session_id: str | None = Field(default=None, max_length=80)


class DocumentSummaryDto(BaseModel):
    doc_id: str
    filename: str
    title: str
    regulation_type: str
    regulation_number: str
    regulation_year: str
    about: str
    enacted_date: str
    promulgated_date: str
    lembaran_negara: str
    signatories: list[str]
    status: str
    total_pages: int
    chunk_count: int
    visual_element_count: int
    average_ocr_noise: float
    source_url: str | None = None
    created_at: str
    updated_at: str
