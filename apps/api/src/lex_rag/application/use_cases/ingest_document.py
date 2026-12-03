"""Use-Case: Ingest & Multimodal-Extract a Scanned Indonesian Legal PDF."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from lex_rag.application.ports import (
    DocumentRepositoryPort,
    HybridKnowledgeIndexPort,
    MultimodalModelPort,
    PdfRasterizerPort,
)
from lex_rag.domain.entities import (
    DocumentStatus,
    ExtractedPage,
    LegalDocument,
    VisualElement,
    generate_uuidv7,
)
from lex_rag.domain.errors import (
    DomainError,
    InvalidDocumentError,
    ProviderConfigurationError,
)
from lex_rag.domain.lex_parser import (
    extract_pasal_labels,
    segment_indonesian_legal_clauses,
)
from lex_rag.domain.result import Result


@dataclass(frozen=True, slots=True)
class IngestPdfCommand:
    pdf_path: Path
    filename: str
    source_url: str | None = None
    force_reingest: bool = False
    dpi: int = 200
    max_concurrent_pages: int = 3
    use_vision_model: bool = True
    on_progress: Callable[[str, int, int], None] | None = None


class IngestScannedPdfUseCase:
    """
    Single-responsibility command handler:
    1. Validates %PDF- header and computes SHA-256 content hash for deduplication.
    2. Rasterizes scanned PDF pages into high-DPI PNGs via PdfRasterizerPort.
    3. Extracts clean Indonesian legal text + visual elements (Garuda, stamps, signatures,
       tables, diagrams, bounding boxes) concurrently via Vision-Language Model.
    4. Segments Indonesian legal clauses (Konsiderans, BAB, Pasal, Ayat, Pengesahan, Visual).
    5. Indexes multimodal chunks into LightRAG Knowledge Graph + Vector + Lexical index.
    """

    def __init__(
        self,
        repository: DocumentRepositoryPort,
        rasterizer: PdfRasterizerPort,
        model: MultimodalModelPort,
        index: HybridKnowledgeIndexPort,
    ) -> None:
        self._repo = repository
        self._rasterizer = rasterizer
        self._model = model
        self._index = index

    async def execute(self, cmd: IngestPdfCommand) -> Result[LegalDocument, DomainError]:
        if not cmd.pdf_path.is_file():
            return Result.fail(InvalidDocumentError(f"PDF file not found: {cmd.pdf_path.name}"))

        raw_bytes = cmd.pdf_path.read_bytes()
        if len(raw_bytes) < 64 or not raw_bytes.startswith(b"%PDF-"):
            return Result.fail(
                InvalidDocumentError("Uploaded file is not a valid PDF (%PDF- signature missing).")
            )

        sha256 = hashlib.sha256(raw_bytes).hexdigest()
        existing = self._repo.get_by_sha256(sha256)
        if existing and existing.status == DocumentStatus.READY and not cmd.force_reingest:
            return Result.ok(existing)

        if cmd.use_vision_model and not self._model.is_configured():
            return Result.fail(
                ProviderConfigurationError(
                    f"Active provider '{self._model.provider_name}' is missing API credentials. "
                    "Set GEMINI_API_KEY in .env (or switch LLM_PROVIDER=local_openai)."
                )
            )

        doc_id = existing.doc_id if existing else generate_uuidv7()
        raster_pages = self._rasterizer.inspect_and_rasterize(
            pdf_path=cmd.pdf_path,
            doc_id=doc_id,
            dpi=cmd.dpi,
        )
        if not raster_pages:
            return Result.fail(InvalidDocumentError("PDF contains zero readable pages."))

        doc = LegalDocument(
            doc_id=doc_id,
            filename=cmd.filename,
            sha256=sha256,
            size_bytes=len(raw_bytes),
            total_pages=len(raster_pages),
            source_url=cmd.source_url,
        )
        doc.mark_extracting()
        self._repo.save(doc)
        total_pages = len(raster_pages)
        completed_pages = 0
        if cmd.on_progress:
            cmd.on_progress("EXTRACTING", 0, total_pages)

        sem = asyncio.Semaphore(max(1, cmd.max_concurrent_pages))
        merged_meta: dict[str, object] = {"signatories": []}

        async def _process_single_page(p_in):
            nonlocal completed_pages
            async with sem:
                if cmd.use_vision_model:
                    vlm_out = await self._model.extract_scanned_page(
                        page_input=p_in,
                        total_pages=len(raster_pages),
                    )
                else:
                    from lex_rag.application.ports import VlmPageExtractionResult

                    vlm_out = VlmPageExtractionResult(
                        clean_markdown_text=p_in.raw_embedded_ocr,
                        page_summary=f"Halaman {p_in.page_number} (fallback embedded OCR).",
                        visual_elements=[],
                        document_metadata={},
                        extraction_method="embedded_ocr_fallback",
                    )

                enriched_visuals: list[VisualElement] = []
                for vis in vlm_out.visual_elements:
                    crop_rel = None
                    if vis.bbox is not None:
                        crop_rel = self._rasterizer.crop_visual_region(
                            page_image_abs_path=p_in.image_abs_path,
                            doc_id=doc_id,
                            page_number=p_in.page_number,
                            element_id=vis.element_id,
                            bbox=vis.bbox,
                        )
                    enriched_visuals.append(
                        VisualElement(
                            element_id=vis.element_id,
                            page_number=p_in.page_number,
                            category=vis.category,
                            label=vis.label,
                            description=vis.description,
                            extracted_text=vis.extracted_text,
                            bbox=vis.bbox,
                            crop_rel_path=crop_rel,
                            confidence=vis.confidence,
                        )
                    )

                pasals = extract_pasal_labels(vlm_out.clean_markdown_text)
                page_entity = ExtractedPage(
                    page_number=p_in.page_number,
                    width_pt=p_in.width_pt,
                    height_pt=p_in.height_pt,
                    image_rel_path=p_in.image_rel_path,
                    raw_embedded_ocr=p_in.raw_embedded_ocr,
                    ocr_noise_score=p_in.ocr_noise_score,
                    clean_markdown_text=vlm_out.clean_markdown_text,
                    page_summary=vlm_out.page_summary,
                    extraction_method=vlm_out.extraction_method,
                    visual_elements=tuple(enriched_visuals),
                    detected_pasals=pasals,
                )
                completed_pages += 1
                if cmd.on_progress:
                    cmd.on_progress("EXTRACTING", completed_pages, total_pages)
                return page_entity, vlm_out.document_metadata

        try:
            results = await asyncio.gather(*(_process_single_page(p) for p in raster_pages))
            extracted_pages = [item[0] for item in results]
            extracted_pages.sort(key=lambda p: p.page_number)

            all_sigs: list[str] = []
            for _, p_meta in results:
                for key in (
                    "title",
                    "regulation_type",
                    "regulation_number",
                    "regulation_year",
                    "about",
                    "enacted_date",
                    "promulgated_date",
                    "lembaran_negara",
                ):
                    val = str(p_meta.get(key) or "").strip()
                    if val and not merged_meta.get(key):
                        merged_meta[key] = val
                sigs = p_meta.get("signatories")
                if isinstance(sigs, list):
                    for s in sigs:
                        s_clean = str(s).strip()
                        if s_clean and s_clean not in all_sigs:
                            all_sigs.append(s_clean)
            merged_meta["signatories"] = all_sigs

            doc_label = str(merged_meta.get("title") or "").strip()
            if not doc_label:
                reg_type = str(merged_meta.get("regulation_type") or "").strip()
                reg_no = str(merged_meta.get("regulation_number") or "").strip()
                reg_yr = str(merged_meta.get("regulation_year") or "").strip()
                if reg_type and reg_no and reg_yr:
                    doc_label = f"{reg_type} Nomor {reg_no} Tahun {reg_yr}"
                else:
                    doc_label = Path(cmd.filename).stem.replace("_", " ")
                merged_meta["title"] = doc_label

            chunks = segment_indonesian_legal_clauses(
                doc_id=doc_id,
                doc_label=doc_label,
                pages=extracted_pages,
            )
            doc.attach_extraction(pages=extracted_pages, chunks=chunks, metadata=merged_meta)
            self._repo.save(doc)
            if cmd.on_progress:
                cmd.on_progress("INDEXING", total_pages, total_pages)

            await self._index.index_document(doc)
            doc.mark_ready()
            self._repo.save(doc)
            if cmd.on_progress:
                cmd.on_progress("READY", total_pages, total_pages)
            return Result.ok(doc)
        except Exception as exc:
            doc.mark_failed(str(exc))
            self._repo.save(doc)
            raise

