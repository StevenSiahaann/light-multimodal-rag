"""
CLI Runner for Light Multimodal Legal RAG (modeled after RAG-Anything's run_local.py).

Supports:
  --ingest-sample           Download (if needed) & ingest Perpres 76 Tahun 2013
  --file /path/to/law.pdf   Ingest a custom scanned Indonesian legal PDF
  --query "Pertanyaan..."   Ask a multimodal legal question with citations
  --chat                    Interactive terminal Q&A session
  --mode hybrid|local|global|naive
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

API_SRC = Path(__file__).resolve().parent.parent / "apps" / "api" / "src"
if str(API_SRC) not in sys.path:
    sys.path.insert(0, str(API_SRC))


async def run_cli() -> int:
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
    parser = argparse.ArgumentParser(
        description="Light Multimodal RAG CLI for Scanned Indonesian Legal PDFs"
    )
    parser.add_argument("--ingest-sample", action="store_true", help="Ingest Perpres 76 Tahun 2013 sample PDF")
    parser.add_argument("--file", "-f", type=str, help="Path to a scanned PDF file to ingest")
    parser.add_argument("--force", action="store_true", help="Force re-extraction even if SHA-256 cached")
    parser.add_argument("--query", "-q", type=str, help="Single multimodal legal query")
    parser.add_argument("--chat", "-c", action="store_true", help="Interactive chat session")
    parser.add_argument(
        "--mode",
        default="hybrid",
        choices=["hybrid", "local", "global", "naive"],
        help="LightRAG retrieval mode",
    )
    parser.add_argument("--no-vlm", action="store_true", help="Disable VLM page image attachment at query time")
    args = parser.parse_args()

    settings = load_settings()
    repo = JsonDocumentRepository(settings.storage_dir)
    rasterizer = PdfiumRasterizerAdapter(settings.pages_dir)
    model = create_multimodal_provider(settings)
    index = LightRagHybridIndexAdapter(settings.lightrag_dir, repo, model)

    print(
        f"[Konfigurasi] Provider={model.provider_name} | LLM={model.llm_model_name} "
        f"| Vision={model.vision_model_name} | Embed={model.embedding_model_name} ({model.embedding_dim}d)"
    )

    ingest_uc = IngestScannedPdfUseCase(repo, rasterizer, model, index)
    query_uc = QueryMultimodalRagUseCase(repo, model, index)

    if args.ingest_sample or args.file:
        target_pdf = Path(args.file) if args.file else settings.sample_pdf_path
        if args.ingest_sample and not target_pdf.is_file():
            from download_sample import DEFAULT_SAMPLE_URL, download_sample_pdf

            download_sample_pdf(DEFAULT_SAMPLE_URL, target_pdf)

        print(f"\n[Ingest] Mengekstrak teks + elemen visual dari '{target_pdf.name}'...")
        res = await ingest_uc.execute(
            IngestPdfCommand(
                pdf_path=target_pdf,
                filename=target_pdf.name,
                source_url=(
                    "https://peraturan.bpk.go.id/Download/262265/Perpres%2076%202013.pdf"
                    if args.ingest_sample
                    else None
                ),
                force_reingest=args.force,
                dpi=settings.render_dpi,
                max_concurrent_pages=settings.max_concurrent_pages,
            )
        )
        if res.is_err:
            print(f"[GAGAL] {res.error.code}: {res.error.detail}", file=sys.stderr)
            return 1
        doc = res.value
        print(
            json.dumps(
                {
                    "doc_id": doc.doc_id,
                    "title": doc.title,
                    "pages": doc.total_pages,
                    "chunks": len(doc.chunks),
                    "visual_elements": doc.visual_element_count,
                    "avg_embedded_ocr_noise": doc.average_ocr_noise,
                    "signatories": doc.signatories,
                },
                indent=2,
                ensure_ascii=False,
            )
        )

    if args.query:
        q_res = await query_uc.execute(
            QueryRagCommand(
                query=args.query,
                mode=args.mode,
                vlm_enhanced=not args.no_vlm,
            )
        )
        if q_res.is_err:
            print(f"[GAGAL] {q_res.error.code}: {q_res.error.detail}", file=sys.stderr)
            return 1
        out = q_res.value
        print("\n" + "=" * 72)
        print(f"Jawaban ({out.provider}/{out.model} | {out.latency_ms} ms | Halaman VLM: {out.inspected_pages}):")
        print("=" * 72)
        print(out.answer)
        print("\n--- Kutipan Bukti ---")
        for c in out.citations:
            print(f"• {c.citation_label} [{c.source_channel}, skor={c.score}]")

    if args.chat:
        print("\nMode Tanya Hukum Interaktif (ketik 'keluar' atau 'exit' untuk berhenti)")
        while True:
            try:
                user_q = input("\n[Tanya Hukum] > ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nSelesai.")
                break
            if not user_q:
                continue
            if user_q.lower() in {"exit", "quit", "keluar", "q"}:
                break
            q_res = await query_uc.execute(
                QueryRagCommand(query=user_q, mode=args.mode, vlm_enhanced=not args.no_vlm)
            )
            if q_res.is_err:
                print(f"[{q_res.error.code}] {q_res.error.detail}")
                continue
            out = q_res.value
            print("\n" + "-" * 64)
            print(out.answer)
            print("-" * 64)
            print(
                "Bukti: "
                + " | ".join(c.citation_label for c in out.citations[:4])
                + f" ({out.latency_ms} ms)"
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_cli()))
