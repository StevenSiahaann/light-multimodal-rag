"""
Indonesian Legal Hierarchy Segmenter, OCR Scan-Noise Detector, and OWASP LLM01 Guardrail.
Specifically tailored for Indonesian statutory instruments (UU, Perpres, PP, Permen).
"""

from __future__ import annotations

import re

from lex_rag.domain.entities import (
    ExtractedPage,
    LegalClauseChunk,
    generate_uuidv7,
)

# Regexes matching canonical Indonesian statutory structure
RE_BAB = re.compile(r"^\s*(BAB\s+[IVXLCDM]+(?:\s+[^\n]+)?)", re.IGNORECASE | re.MULTILINE)
RE_BAGIAN = re.compile(
    r"^\s*(Bagian\s+(?:Kesatu|Kedua|Ketiga|Keempat|Kelima|Keenam|Ketujuh|Kedelapan|Kesembilan|Kesepuluh)[^\n]*)",
    re.IGNORECASE | re.MULTILINE,
)
RE_PASAL_HEADER = re.compile(r"(?:^|\n)\s*(Pasal\s+(\d+[A-Z]?))\s*(?=\n|$)", re.IGNORECASE)
RE_AYAT = re.compile(r"\((\d+)\)")
RE_KONSIDERANS = re.compile(r"\b(Menimbang|Mengingat|MEMUTUSKAN|Menetapkan)\b", re.IGNORECASE)
RE_PENGESAHAN = re.compile(
    r"\b(Ditetapkan\s+di\s+Jakarta|Diundangkan\s+di\s+Jakarta|LEMBARAN\s+NEGARA|Salinan\s+sesuai\s+dengan\s+aslinya)\b",
    re.IGNORECASE,
)

# OWASP LLM01 Heuristic Prompt Injection Patterns
INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"abaikan\s+(semua\s+)?instruksi\s+sebelumnya", re.IGNORECASE),
    re.compile(r"(reveal|print|dump)\s+(your\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"\bDAN\s+mode\b", re.IGNORECASE),
    re.compile(r"</?untrusted_user_query>", re.IGNORECASE),
)

# OCR artifact patterns typical in scanned Indonesian JDIH PDFs
OCR_GARBAGE_TOKENS = re.compile(
    r"(?:[~`^|•·]{2,}|[,/.;:]{3,}|\b[b-df-hj-np-tv-z]{5,}\b|[A-Za-z]\d[A-Za-z]|[a-z][A-Z][a-z])"
)


def detect_prompt_injection(query: str) -> bool:
    """Return True if query matches OWASP LLM01 instruction-override patterns."""
    cleaned = query.strip()
    return any(pattern.search(cleaned) for pattern in INJECTION_PATTERNS)


def compute_ocr_noise_score(raw_text: str) -> float:
    """
    Estimate scan OCR corruption ratio in [0.0, 1.0].
    High scores indicate mangled tokens (e.g. 'bcrz', 'negLrmasi', 'diund:g~·-') or missing text.
    """
    stripped = raw_text.strip()
    if not stripped:
        return 1.0
    words = stripped.split()
    if not words:
        return 1.0
    weird_hits = len(OCR_GARBAGE_TOKENS.findall(stripped))
    non_alnum_chars = sum(
        1 for ch in stripped if not (ch.isalnum() or ch.isspace() or ch in ".,;:()-/\"'%")
    )
    token_ratio = weird_hits / max(len(words), 1)
    char_ratio = non_alnum_chars / max(len(stripped), 1)
    short_penalty = 0.35 if len(stripped) < 180 else 0.0
    return round(min(1.0, token_ratio * 3.5 + char_ratio * 4.0 + short_penalty), 3)


def extract_pasal_labels(text: str) -> tuple[str, ...]:
    found: list[str] = []
    for match in RE_PASAL_HEADER.finditer(text):
        label = f"Pasal {match.group(2)}"
        if label not in found:
            found.append(label)
    return tuple(found)


def segment_indonesian_legal_clauses(
    doc_id: str,
    doc_label: str,
    pages: list[ExtractedPage],
) -> list[LegalClauseChunk]:
    """
    Segment extracted pages into Indonesian legal hierarchy chunks (Konsiderans, BAB/Pasal,
    Pengesahan) plus explicit Visual Artifact chunks so both textual & visual queries retrieve
    rich, accurately cited context.
    """
    chunks: list[LegalClauseChunk] = []
    current_bab: str | None = None
    current_bagian: str | None = None
    current_pasal: str | None = None

    for page in pages:
        text = page.clean_markdown_text.strip()
        vis_ids = tuple(v.element_id for v in page.visual_elements)

        # Update active BAB / Bagian if present on page
        bab_matches = RE_BAB.findall(text)
        if bab_matches:
            current_bab = " ".join(bab_matches[0].split())
        bagian_matches = RE_BAGIAN.findall(text)
        if bagian_matches:
            current_bagian = " ".join(bagian_matches[0].split())

        if text:
            pasal_matches = list(RE_PASAL_HEADER.finditer(text))
            if pasal_matches:
                # Capture any preamble or continuation of previous page's active Pasal
                prefix = text[: pasal_matches[0].start()].strip()
                if len(prefix) >= 40:
                    if RE_KONSIDERANS.search(prefix):
                        ctype = "konsiderans"
                        prefix_pasal = None
                        prefix_cite = f"{doc_label} — Hal. {page.page_number} (Konsiderans)"
                    elif current_pasal is not None:
                        ctype = "pasal"
                        prefix_pasal = current_pasal
                        prefix_cite = (
                            f"{doc_label} — {current_pasal} (lanjutan, Hal. {page.page_number})"
                        )
                    else:
                        ctype = "general"
                        prefix_pasal = None
                        prefix_cite = f"{doc_label} — Hal. {page.page_number} (Pengantar/Konteks)"

                    chunks.append(
                        LegalClauseChunk(
                            chunk_id=generate_uuidv7(),
                            doc_id=doc_id,
                            page_number=page.page_number,
                            clause_type=ctype,
                            citation_label=prefix_cite,
                            text=prefix,
                            bab=current_bab,
                            bagian=current_bagian,
                            pasal=prefix_pasal,
                            visual_element_ids=vis_ids,
                        )
                    )

                for idx, match in enumerate(pasal_matches):
                    pasal_label = f"Pasal {match.group(2)}"
                    current_pasal = pasal_label
                    start_pos = match.start()
                    end_pos = (
                        pasal_matches[idx + 1].start()
                        if idx + 1 < len(pasal_matches)
                        else len(text)
                    )
                    clause_body = text[start_pos:end_pos].strip()
                    ayats = RE_AYAT.findall(clause_body)
                    ayat_str = f"Ayat ({'), ('.join(dict.fromkeys(ayats))})" if ayats else None
                    cite = f"{doc_label} — {pasal_label}"
                    if ayat_str:
                        cite += f" {ayat_str}"
                    cite += f" (Hal. {page.page_number})"

                    chunks.append(
                        LegalClauseChunk(
                            chunk_id=generate_uuidv7(),
                            doc_id=doc_id,
                            page_number=page.page_number,
                            clause_type="pasal",
                            citation_label=cite,
                            text=clause_body,
                            bab=current_bab,
                            bagian=current_bagian,
                            pasal=pasal_label,
                            ayat=ayat_str,
                            visual_element_ids=vis_ids,
                        )
                    )
            else:
                if RE_PENGESAHAN.search(text):
                    current_pasal = None
                    ctype = "pengesahan"
                    section_tag = "Blok Pengesahan & Pengundangan"
                    page_pasal = None
                elif RE_KONSIDERANS.search(text):
                    current_pasal = None
                    ctype = "konsiderans"
                    section_tag = "Judul & Konsiderans (Menimbang/Mengingat)"
                    page_pasal = None
                elif current_pasal is not None:
                    ctype = "pasal"
                    section_tag = f"{current_pasal} (lanjutan)"
                    page_pasal = current_pasal
                else:
                    ctype = "general"
                    section_tag = f"Bagian Teks Hal. {page.page_number}"
                    page_pasal = None

                chunks.append(
                    LegalClauseChunk(
                        chunk_id=generate_uuidv7(),
                        doc_id=doc_id,
                        page_number=page.page_number,
                        clause_type=ctype,
                        citation_label=f"{doc_label} — {section_tag} (Hal. {page.page_number})",
                        text=text,
                        bab=current_bab,
                        bagian=current_bagian,
                        pasal=page_pasal,
                        visual_element_ids=vis_ids,
                    )
                )

        # Create dedicated Multimodal Visual Artifact chunks (inspired by RAG-Anything content_list)
        for vis in page.visual_elements:
            vis_text_lines = [
                f"[ELEMEN VISUAL DOKUMEN HUKUM — {vis.category.upper()}]",
                f"Dokumen: {doc_label} | Halaman Scan: {page.page_number}",
                f"Label Visual: {vis.label}",
                f"Deskripsi Visual: {vis.description}",
            ]
            if vis.extracted_text.strip():
                vis_text_lines.append(f"Teks pada Elemen Visual: {vis.extracted_text.strip()}")

            chunks.append(
                LegalClauseChunk(
                    chunk_id=generate_uuidv7(),
                    doc_id=doc_id,
                    page_number=page.page_number,
                    clause_type="visual_artifact",
                    citation_label=f"{doc_label} — [Visual: {vis.label}] (Hal. {page.page_number})",
                    text="\n".join(vis_text_lines),
                    bab=current_bab,
                    visual_element_ids=(vis.element_id,),
                )
            )

    return chunks

