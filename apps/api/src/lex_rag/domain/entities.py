"""Rich Domain Entities & Value Objects for Scanned Indonesian Legal Documents."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

VisualCategory = Literal[
    "garuda_emblem",
    "letterhead",
    "table",
    "diagram_flowchart",
    "signature_block",
    "official_stamp",
    "salinan_seal",
    "marginal_layout",
]

ClauseType = Literal[
    "konsiderans",
    "pasal",
    "penjelasan",
    "pengesahan",
    "visual_artifact",
    "general",
]


class DocumentStatus(StrEnum):
    PENDING = "PENDING"
    EXTRACTING = "EXTRACTING"
    INDEXING = "INDEXING"
    READY = "READY"
    FAILED = "FAILED"


def generate_uuidv7() -> str:
    """Generate RFC 9562 time-ordered UUIDv7 string without external dependencies."""
    unix_ts_ms = int(time.time() * 1000) & ((1 << 48) - 1)
    rand_bytes = os.urandom(10)
    rand_a = int.from_bytes(rand_bytes[:2], "big") & 0x0FFF
    rand_b = int.from_bytes(rand_bytes[2:], "big") & ((1 << 62) - 1)

    uuid_int = (
        (unix_ts_ms << 80)
        | (0x7 << 76)
        | (rand_a << 64)
        | (0b10 << 62)
        | rand_b
    )
    hex_str = f"{uuid_int:032x}"
    return f"{hex_str[:8]}-{hex_str[8:12]}-{hex_str[12:16]}-{hex_str[16:20]}-{hex_str[20:]}"


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """Normalized [0..1000] coordinates (ymin, xmin, ymax, xmax) on a scanned page."""

    ymin: int
    xmin: int
    ymax: int
    xmax: int

    def clamp(self) -> BoundingBox:
        y0 = max(0, min(1000, min(self.ymin, self.ymax)))
        y1 = max(0, min(1000, max(self.ymin, self.ymax)))
        x0 = max(0, min(1000, min(self.xmin, self.xmax)))
        x1 = max(0, min(1000, max(self.xmin, self.xmax)))
        return BoundingBox(ymin=y0, xmin=x0, ymax=max(y0 + 10, y1), xmax=max(x0 + 10, x1))

    def to_dict(self) -> dict[str, int]:
        c = self.clamp()
        return {"ymin": c.ymin, "xmin": c.xmin, "ymax": c.ymax, "xmax": c.xmax}


@dataclass(frozen=True, slots=True)
class VisualElement:
    element_id: str
    page_number: int
    category: VisualCategory
    label: str
    description: str
    extracted_text: str = ""
    bbox: BoundingBox | None = None
    crop_rel_path: str | None = None
    confidence: float = 0.92


@dataclass(frozen=True, slots=True)
class LegalClauseChunk:
    chunk_id: str
    doc_id: str
    page_number: int
    clause_type: ClauseType
    citation_label: str
    text: str
    bab: str | None = None
    bagian: str | None = None
    pasal: str | None = None
    ayat: str | None = None
    visual_element_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ExtractedPage:
    page_number: int
    width_pt: float
    height_pt: float
    image_rel_path: str
    raw_embedded_ocr: str
    ocr_noise_score: float
    clean_markdown_text: str
    page_summary: str
    extraction_method: Literal["vlm_vision", "embedded_ocr_fallback"]
    visual_elements: tuple[VisualElement, ...] = ()
    detected_pasals: tuple[str, ...] = ()


@dataclass
class LegalDocument:
    """Rich Domain Entity enforcing lifecycle invariants for ingested Indonesian regulations."""

    doc_id: str
    filename: str
    sha256: str
    size_bytes: int
    total_pages: int
    status: DocumentStatus = DocumentStatus.PENDING
    title: str = ""
    regulation_type: str = ""
    regulation_number: str = ""
    regulation_year: str = ""
    about: str = ""
    enacted_date: str = ""
    promulgated_date: str = ""
    lembaran_negara: str = ""
    signatories: list[str] = field(default_factory=list)
    source_url: str | None = None
    pages: list[ExtractedPage] = field(default_factory=list)
    chunks: list[LegalClauseChunk] = field(default_factory=list)
    error_message: str | None = None
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def mark_extracting(self) -> None:
        self.status = DocumentStatus.EXTRACTING
        self.updated_at = datetime.now(UTC).isoformat()

    def attach_extraction(
        self,
        pages: list[ExtractedPage],
        chunks: list[LegalClauseChunk],
        metadata: dict[str, object],
    ) -> None:
        if not pages:
            raise ValueError("Cannot attach empty page list to LegalDocument.")
        self.pages = pages
        self.chunks = chunks
        self.title = str(metadata.get("title") or self.title or self.filename)
        self.regulation_type = str(metadata.get("regulation_type") or self.regulation_type)
        self.regulation_number = str(metadata.get("regulation_number") or self.regulation_number)
        self.regulation_year = str(metadata.get("regulation_year") or self.regulation_year)
        self.about = str(metadata.get("about") or self.about)
        self.enacted_date = str(metadata.get("enacted_date") or self.enacted_date)
        self.promulgated_date = str(metadata.get("promulgated_date") or self.promulgated_date)
        self.lembaran_negara = str(metadata.get("lembaran_negara") or self.lembaran_negara)
        sigs = metadata.get("signatories")
        if isinstance(sigs, list):
            self.signatories = [str(s) for s in sigs if str(s).strip()]
        self.status = DocumentStatus.INDEXING
        self.updated_at = datetime.now(UTC).isoformat()

    def mark_ready(self) -> None:
        if not self.pages:
            raise ValueError("Document cannot transition to READY without extracted pages.")
        self.status = DocumentStatus.READY
        self.error_message = None
        self.updated_at = datetime.now(UTC).isoformat()

    def mark_failed(self, reason: str) -> None:
        self.status = DocumentStatus.FAILED
        self.error_message = reason
        self.updated_at = datetime.now(UTC).isoformat()

    @property
    def visual_element_count(self) -> int:
        return sum(len(p.visual_elements) for p in self.pages)

    @property
    def average_ocr_noise(self) -> float:
        if not self.pages:
            return 0.0
        return round(sum(p.ocr_noise_score for p in self.pages) / len(self.pages), 3)

