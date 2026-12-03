"""Filesystem JSON Document & Idempotency Repository with Atomic Writes."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from lex_rag.domain.entities import (
    BoundingBox,
    DocumentStatus,
    ExtractedPage,
    LegalClauseChunk,
    LegalDocument,
    VisualElement,
)


class JsonDocumentRepository:
    def __init__(self, storage_dir: Path) -> None:
        self._storage_dir = storage_dir
        self._docs_dir = storage_dir / "documents"
        self._idemp_dir = storage_dir / "idempotency"
        self._sessions_dir = storage_dir / "sessions"
        self._docs_dir.mkdir(parents=True, exist_ok=True)
        self._idemp_dir.mkdir(parents=True, exist_ok=True)
        self._sessions_dir.mkdir(parents=True, exist_ok=True)

    def save(self, document: LegalDocument) -> None:
        payload = asdict(document)
        payload["status"] = document.status.value
        target = self._docs_dir / f"{document.doc_id}.json"
        tmp = self._docs_dir / f".{document.doc_id}.json.tmp"
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(target)

    def get_by_id(self, doc_id: str) -> LegalDocument | None:
        safe_id = "".join(ch for ch in doc_id if ch.isalnum() or ch in "-_")
        target = self._docs_dir / f"{safe_id}.json"
        if not target.is_file():
            return None
        return self._deserialize(json.loads(target.read_text(encoding="utf-8")))

    def get_by_sha256(self, sha256: str) -> LegalDocument | None:
        for doc in self.list_all():
            if doc.sha256 == sha256:
                return doc
        return None

    def list_all(self) -> list[LegalDocument]:
        docs: list[LegalDocument] = []
        for path in sorted(self._docs_dir.glob("*.json")):
            try:
                docs.append(self._deserialize(json.loads(path.read_text(encoding="utf-8"))))
            except Exception:
                continue
        docs.sort(key=lambda d: d.created_at, reverse=True)
        return docs

    def resolve_asset_path(self, rel_path: str) -> Path:
        candidate = (self._storage_dir / rel_path).resolve()
        root_resolved = self._storage_dir.resolve()
        if not str(candidate).startswith(str(root_resolved)):
            raise ValueError("Blocked path traversal outside storage directory.")
        return candidate

    def get_idempotency_record(self, scoped_key: str) -> dict[str, object] | None:
        safe = "".join(ch if ch.isalnum() else "_" for ch in scoped_key)[:120]
        p = self._idemp_dir / f"{safe}.json"
        if not p.is_file():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    def save_idempotency_record(
        self, scoped_key: str, record: dict[str, object]
    ) -> None:
        safe = "".join(ch if ch.isalnum() else "_" for ch in scoped_key)[:120]
        p = self._idemp_dir / f"{safe}.json"
        p.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")

    def delete_idempotency_record(self, scoped_key: str) -> None:
        safe = "".join(ch if ch.isalnum() else "_" for ch in scoped_key)[:120]
        p = self._idemp_dir / f"{safe}.json"
        p.unlink(missing_ok=True)

    def get_chat_session(self, session_id: str) -> dict[str, object] | None:
        safe = "".join(ch for ch in session_id if ch.isalnum() or ch in "-_")[:80]
        if not safe:
            return None
        p = self._sessions_dir / f"{safe}.json"
        if not p.is_file():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    def save_chat_session(self, session_id: str, session_data: dict[str, object]) -> None:
        safe = "".join(ch for ch in session_id if ch.isalnum() or ch in "-_")[:80]
        target = self._sessions_dir / f"{safe}.json"
        tmp = self._sessions_dir / f".{safe}.json.tmp"
        tmp.write_text(json.dumps(session_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(target)

    def list_chat_sessions(self, limit: int = 20) -> list[dict[str, object]]:
        items: list[dict[str, object]] = []
        for path in self._sessions_dir.glob("*.json"):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                turns = raw.get("turns", [])
                items.append(
                    {
                        "session_id": raw.get("session_id", path.stem),
                        "title": raw.get("title", "Percakapan Baru"),
                        "turn_count": len(turns) if isinstance(turns, list) else 0,
                        "updated_at": raw.get("updated_at", ""),
                    }
                )
            except Exception:
                continue
        items.sort(key=lambda x: str(x.get("updated_at", "")), reverse=True)
        return items[:limit]

    def delete_chat_session(self, session_id: str) -> bool:
        safe = "".join(ch for ch in session_id if ch.isalnum() or ch in "-_")[:80]
        p = self._sessions_dir / f"{safe}.json"
        if p.is_file():
            p.unlink()
            return True
        return False

    @staticmethod
    def _deserialize(raw: dict[str, object]) -> LegalDocument:
        pages: list[ExtractedPage] = []
        for p in raw.get("pages", []):  # type: ignore[union-attr]
            visuals: list[VisualElement] = []
            for v in p.get("visual_elements", []):
                bbox_raw = v.get("bbox")
                bbox = (
                    BoundingBox(
                        ymin=int(bbox_raw["ymin"]),
                        xmin=int(bbox_raw["xmin"]),
                        ymax=int(bbox_raw["ymax"]),
                        xmax=int(bbox_raw["xmax"]),
                    )
                    if isinstance(bbox_raw, dict)
                    else None
                )
                visuals.append(
                    VisualElement(
                        element_id=str(v["element_id"]),
                        page_number=int(v["page_number"]),
                        category=v["category"],
                        label=str(v["label"]),
                        description=str(v["description"]),
                        extracted_text=str(v.get("extracted_text", "")),
                        bbox=bbox,
                        crop_rel_path=v.get("crop_rel_path"),
                        confidence=float(v.get("confidence", 0.9)),
                    )
                )
            pages.append(
                ExtractedPage(
                    page_number=int(p["page_number"]),
                    width_pt=float(p["width_pt"]),
                    height_pt=float(p["height_pt"]),
                    image_rel_path=str(p["image_rel_path"]),
                    raw_embedded_ocr=str(p.get("raw_embedded_ocr", "")),
                    ocr_noise_score=float(p.get("ocr_noise_score", 0.0)),
                    clean_markdown_text=str(p.get("clean_markdown_text", "")),
                    page_summary=str(p.get("page_summary", "")),
                    extraction_method=p.get("extraction_method", "vlm_vision"),
                    visual_elements=tuple(visuals),
                    detected_pasals=tuple(p.get("detected_pasals", [])),
                )
            )

        chunks: list[LegalClauseChunk] = []
        for c in raw.get("chunks", []):  # type: ignore[union-attr]
            chunks.append(
                LegalClauseChunk(
                    chunk_id=str(c["chunk_id"]),
                    doc_id=str(c["doc_id"]),
                    page_number=int(c["page_number"]),
                    clause_type=c["clause_type"],
                    citation_label=str(c["citation_label"]),
                    text=str(c["text"]),
                    bab=c.get("bab"),
                    bagian=c.get("bagian"),
                    pasal=c.get("pasal"),
                    ayat=c.get("ayat"),
                    visual_element_ids=tuple(c.get("visual_element_ids", [])),
                )
            )

        return LegalDocument(
            doc_id=str(raw["doc_id"]),
            filename=str(raw["filename"]),
            sha256=str(raw["sha256"]),
            size_bytes=int(raw["size_bytes"]),
            total_pages=int(raw["total_pages"]),
            status=DocumentStatus(str(raw.get("status", "PENDING"))),
            title=str(raw.get("title", "")),
            regulation_type=str(raw.get("regulation_type", "")),
            regulation_number=str(raw.get("regulation_number", "")),
            regulation_year=str(raw.get("regulation_year", "")),
            about=str(raw.get("about", "")),
            enacted_date=str(raw.get("enacted_date", "")),
            promulgated_date=str(raw.get("promulgated_date", "")),
            lembaran_negara=str(raw.get("lembaran_negara", "")),
            signatories=[str(x) for x in raw.get("signatories", [])],  # type: ignore[union-attr]
            source_url=raw.get("source_url"),  # type: ignore[arg-type]
            pages=pages,
            chunks=chunks,
            error_message=raw.get("error_message"),  # type: ignore[arg-type]
            created_at=str(raw.get("created_at", "")),
            updated_at=str(raw.get("updated_at", "")),
        )

