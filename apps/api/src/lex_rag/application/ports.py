"""Application Layer Ports (Outward Interfaces) adhering to Clean Architecture."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from lex_rag.domain.entities import (
    BoundingBox,
    LegalDocument,
    VisualElement,
)


@dataclass(frozen=True, slots=True)
class RasterizedPageInput:
    page_number: int
    width_pt: float
    height_pt: float
    image_abs_path: Path
    image_rel_path: str
    raw_embedded_ocr: str
    ocr_noise_score: float


@dataclass(frozen=True, slots=True)
class VlmPageExtractionResult:
    clean_markdown_text: str
    page_summary: str
    visual_elements: list[VisualElement]
    document_metadata: dict[str, object]
    extraction_method: Literal["vlm_vision", "embedded_ocr_fallback"]


@dataclass(frozen=True, slots=True)
class RetrievedContextHit:
    chunk_id: str
    doc_id: str
    doc_title: str
    page_number: int
    clause_type: str
    citation_label: str
    pasal: str | None
    text: str
    score: float
    page_image_rel_path: str
    visual_elements: tuple[VisualElement, ...] = ()
    source_channel: Literal[
        "rrf_multimodal_fusion",
        "lightrag_graph",
        "multimodal_dense",
        "lexical_bm25",
    ] = "rrf_multimodal_fusion"


class PdfRasterizerPort(Protocol):
    def inspect_and_rasterize(
        self,
        pdf_path: Path,
        doc_id: str,
        dpi: int = 200,
    ) -> list[RasterizedPageInput]: ...

    def crop_visual_region(
        self,
        page_image_abs_path: Path,
        doc_id: str,
        page_number: int,
        element_id: str,
        bbox: BoundingBox,
    ) -> str | None: ...


class MultimodalModelPort(Protocol):
    @property
    def provider_name(self) -> str: ...

    @property
    def llm_model_name(self) -> str: ...

    @property
    def vision_model_name(self) -> str: ...

    @property
    def embedding_model_name(self) -> str: ...

    @property
    def embedding_dim(self) -> int: ...

    def is_configured(self) -> bool: ...

    async def extract_scanned_page(
        self,
        page_input: RasterizedPageInput,
        total_pages: int,
    ) -> VlmPageExtractionResult: ...

    async def generate_grounded_answer(
        self,
        system_prompt: str,
        framed_prompt: str,
        page_image_paths: list[Path] | None = None,
    ) -> str: ...

    async def complete_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        history_messages: list[dict[str, str]] | None = None,
    ) -> str: ...

    async def embed_texts(
        self,
        texts: list[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[list[float]]: ...

    async def embed_image(
        self,
        image_path: Path,
        caption_fallback: str = "",
    ) -> list[float] | None: ...


class HybridKnowledgeIndexPort(Protocol):
    async def index_document(
        self,
        document: LegalDocument,
    ) -> None: ...

    async def search(
        self,
        query: str,
        mode: Literal["hybrid", "local", "global", "naive"] = "hybrid",
        top_k: int = 6,
        doc_id_filter: str | None = None,
    ) -> tuple[list[RetrievedContextHit], str]: ...

    def get_graph_summary(self, limit_nodes: int = 60) -> dict[str, object]: ...


class DocumentRepositoryPort(Protocol):
    def save(self, document: LegalDocument) -> None: ...

    def get_by_id(self, doc_id: str) -> LegalDocument | None: ...

    def get_by_sha256(self, sha256: str) -> LegalDocument | None: ...

    def list_all(self) -> list[LegalDocument]: ...

    def resolve_asset_path(self, rel_path: str) -> Path: ...

    def get_idempotency_record(self, scoped_key: str) -> dict[str, object] | None: ...

    def save_idempotency_record(
        self, scoped_key: str, record: dict[str, object]
    ) -> None: ...

    def delete_idempotency_record(self, scoped_key: str) -> None: ...

    def get_chat_session(self, session_id: str) -> dict[str, object] | None: ...

    def save_chat_session(
        self, session_id: str, session_data: dict[str, object]
    ) -> None: ...

    def list_chat_sessions(self, limit: int = 20) -> list[dict[str, object]]: ...

    def delete_chat_session(self, session_id: str) -> bool: ...
