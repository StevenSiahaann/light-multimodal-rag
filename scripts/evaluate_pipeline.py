"""
Multimodal Benchmark & Scan-Quality Audit for Perpres Nomor 76 Tahun 2013.

Modes:
  1. Default (`--scan-audit`): Deterministic offline audit of Perpres_76_2013.pdf measuring
     embedded scan OCR noise across all 14 pages, rasterization speed, and clause segmentation.
  2. Live RAG Benchmark (`--live`): Runs full Vision-LLM ingestion (if not already indexed) and
     executes 6 benchmark questions (3 statutory Pasal queries + 3 visual/scan-artifact queries),
     scoring page recall and keyword grounding.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

API_SRC = Path(__file__).resolve().parent.parent / "apps" / "api" / "src"
if str(API_SRC) not in sys.path:
    sys.path.insert(0, str(API_SRC))

BENCHMARK_SUITE = [
    {
        "id": "TEXT-01",
        "modality": "text_pasal",
        "question": "Apa pengertian Pengaduan dan Pengelola pengaduan menurut Pasal 1 Perpres Nomor 76 Tahun 2013?",
        "expected_pages": [2, 3],
        "expected_terms": ["pengaduan", "pengelola", "pasal 1"],
    },
    {
        "id": "TEXT-02",
        "modality": "text_pasal",
        "question": "Apa kewajiban penyelenggara pelayanan publik terkait penyediaan sarana pengaduan dalam Pasal 3?",
        "expected_pages": [5],
        "expected_terms": ["sarana", "penyelenggara", "pasal 3"],
    },
    {
        "id": "TEXT-03",
        "modality": "text_pasal",
        "question": "Apa saja larangan bagi pengelola pengaduan menurut Perpres Nomor 76 Tahun 2013?",
        "expected_pages": [10],
        "expected_terms": ["dilarang", "pengelola"],
    },
    {
        "id": "VISION-01",
        "modality": "vision_header",
        "question": "Lambang negara dan kop resmi apa yang tertera pada bagian atas Halaman 1 dokumen scan Perpres Nomor 76 Tahun 2013?",
        "expected_pages": [1],
        "expected_terms": ["garuda", "presiden"],
    },
    {
        "id": "VISION-02",
        "modality": "vision_promulgation",
        "question": "Siapa Presiden Republik Indonesia yang menetapkan dan Menteri Hukum dan HAM yang mengundangkan Perpres Nomor 76 Tahun 2013 pada Halaman 13–14?",
        "expected_pages": [13, 14],
        "expected_terms": ["susilo bambang yudhoyono", "amir syamsuddin"],
    },
    {
        "id": "VISION-03",
        "modality": "vision_stamp_signature",
        "question": "Pada blok 'Salinan sesuai dengan aslinya' di Halaman 14, instansi apa yang tertera pada stempel/kop pengesahan dan siapa pejabat yang menandatanganinya?",
        "expected_pages": [14],
        "expected_terms": ["sekretariat kabinet", "bistok simbolon"],
    },
]


async def run_evaluation(live: bool) -> int:
    from lex_rag.application.use_cases.ingest_document import (
        IngestPdfCommand,
        IngestScannedPdfUseCase,
    )
    from lex_rag.application.use_cases.query_rag import (
        QueryMultimodalRagUseCase,
        QueryRagCommand,
    )
    from lex_rag.infrastructure.config import load_settings
    from lex_rag.infrastructure.hybrid_index import LightRagHybridIndexAdapter
    from lex_rag.infrastructure.json_repository import JsonDocumentRepository
    from lex_rag.infrastructure.llm_providers import create_multimodal_provider
    from lex_rag.infrastructure.pdf_rasterizer import PdfiumRasterizerAdapter

    settings = load_settings()
    if not settings.sample_pdf_path.is_file():
        print(f"Sample PDF missing at {settings.sample_pdf_path}. Run scripts/download_sample.py first.")
        return 1

    # Always run deterministic scan-corruption audit first
    t0 = time.perf_counter()
    audit_dir = settings.storage_dir / "audit_preview"
    rasterizer = PdfiumRasterizerAdapter(audit_dir)
    raster_pages = rasterizer.inspect_and_rasterize(
        settings.sample_pdf_path, doc_id="perpres_76_2013_audit", dpi=150
    )
    raster_ms = int((time.perf_counter() - t0) * 1000)

    noisy_pages = [
        {
            "page": p.page_number,
            "ocr_noise_score": p.ocr_noise_score,
            "embedded_chars": len(p.raw_embedded_ocr),
            "sample_corrupted_excerpt": p.raw_embedded_ocr[:90].replace("\n", " "),
        }
        for p in sorted(raster_pages, key=lambda x: x.ocr_noise_score, reverse=True)[:5]
    ]

    report: dict[str, object] = {
        "document": settings.sample_pdf_path.name,
        "total_pages": len(raster_pages),
        "rasterization_150dpi_ms": raster_ms,
        "avg_embedded_ocr_noise": round(
            sum(p.ocr_noise_score for p in raster_pages) / len(raster_pages), 3
        ),
        "top_5_noisiest_scanned_pages": noisy_pages,
    }

    if live:
        repo = JsonDocumentRepository(settings.storage_dir)
        prod_rasterizer = PdfiumRasterizerAdapter(settings.pages_dir)
        model = create_multimodal_provider(settings)
        if not model.is_configured():
            print(
                f"ERROR: --live requested, but provider '{model.provider_name}' has no API key in .env.",
                file=sys.stderr,
            )
            return 1
        index = LightRagHybridIndexAdapter(settings.lightrag_dir, repo, model)
        ingest_uc = IngestScannedPdfUseCase(repo, prod_rasterizer, model, index)
        query_uc = QueryMultimodalRagUseCase(repo, model, index)

        ing_res = await ingest_uc.execute(
            IngestPdfCommand(
                pdf_path=settings.sample_pdf_path,
                filename=settings.sample_pdf_path.name,
                dpi=settings.render_dpi,
                max_concurrent_pages=settings.max_concurrent_pages,
            )
        )
        if ing_res.is_err:
            print(f"Ingestion failed: {ing_res.error}", file=sys.stderr)
            return 1

        doc = ing_res.value
        case_results = []
        page_hits = 0
        term_hits = 0
        total_terms = 0

        for item in BENCHMARK_SUITE:
            q_res = await query_uc.execute(
                QueryRagCommand(
                    query=str(item["question"]),
                    mode="hybrid",
                    vlm_enhanced=True,
                    top_k=6,
                    doc_id=doc.doc_id,
                )
            )
            if q_res.is_err:
                case_results.append({"id": item["id"], "error": q_res.error.detail})
                continue
            out = q_res.value
            cited_pages = {c.page_number for c in out.citations}
            expected_pages = set(item["expected_pages"])  # type: ignore[arg-type]
            hit_page = bool(cited_pages & expected_pages)
            if hit_page:
                page_hits += 1

            ans_low = out.answer.lower()
            matched_terms = [
                t for t in item["expected_terms"] if str(t).lower() in ans_low  # type: ignore[union-attr]
            ]
            term_hits += len(matched_terms)
            total_terms += len(item["expected_terms"])  # type: ignore[arg-type]

            case_results.append(
                {
                    "id": item["id"],
                    "modality": item["modality"],
                    "latency_ms": out.latency_ms,
                    "page_recall_hit": hit_page,
                    "cited_pages": sorted(cited_pages),
                    "matched_terms": matched_terms,
                    "answer_preview": out.answer[:240],
                }
            )

        report["live_benchmark"] = {
            "provider": model.provider_name,
            "vision_model": model.vision_model_name,
            "extracted_visual_elements": doc.visual_element_count,
            "segmented_clauses": len(doc.chunks),
            "page_citation_recall": round(page_hits / len(BENCHMARK_SUITE), 3),
            "expected_term_coverage": round(term_hits / max(1, total_terms), 3),
            "cases": case_results,
        }

    out_file = settings.storage_dir / "latest_evaluation_report.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Light Multimodal Legal RAG pipeline")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Execute live VLM ingestion & 6-case multimodal QA benchmark using configured .env provider",
    )
    args = parser.parse_args()
    return asyncio.run(run_evaluation(live=args.live))


if __name__ == "__main__":
    raise SystemExit(main())

