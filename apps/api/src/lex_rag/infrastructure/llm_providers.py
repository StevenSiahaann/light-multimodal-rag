"""
Pluggable Multimodal Model Providers:
1. GeminiMultimodalAdapter (default — Google GenAI SDK: gemini-3.5-flash + gemini-embedding-2 native image+text)
2. OpenAICompatibleMultimodalAdapter (Local LiteLLM / vLLM / Ollama with SSL toggle, or OpenAI API)
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import math
from pathlib import Path
from typing import Literal

import httpx
from google import genai
from google.genai import types
from openai import AsyncOpenAI
from PIL import Image
from pydantic import BaseModel, Field

from lex_rag.application.ports import (
    MultimodalModelPort,
    RasterizedPageInput,
    VlmPageExtractionResult,
)
from lex_rag.domain.entities import (
    BoundingBox,
    VisualCategory,
    VisualElement,
    generate_uuidv7,
)
from lex_rag.infrastructure.config import AppSettings
from lex_rag.infrastructure.observability import log_event

VALID_VISUAL_CATEGORIES: set[str] = {
    "garuda_emblem",
    "letterhead",
    "table",
    "diagram_flowchart",
    "signature_block",
    "official_stamp",
    "salinan_seal",
    "marginal_layout",
}


def _l2_normalize(vec: list[float]) -> list[float]:
    """Ensure unit L2 norm for cosine similarity across Matryoshka/truncated embeddings."""
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return vec
    return [x / norm for x in vec]


class ExtractedVisualSchema(BaseModel):
    category: Literal[
        "garuda_emblem",
        "letterhead",
        "table",
        "diagram_flowchart",
        "signature_block",
        "official_stamp",
        "salinan_seal",
        "marginal_layout",
    ]
    label: str = Field(
        description="Short Indonesian label, e.g. 'Lambang Garuda Presiden RI' or 'Stempel Sekretariat Kabinet'"
    )
    description: str = Field(
        description="Detailed visual description of seals, emblems, signatures, tables, or layout"
    )
    extracted_text: str = Field(
        default="", description="Exact text or markdown table inside this visual region"
    )
    ymin: int = Field(default=0, ge=0, le=1000)
    xmin: int = Field(default=0, ge=0, le=1000)
    ymax: int = Field(default=0, ge=0, le=1000)
    xmax: int = Field(default=0, ge=0, le=1000)


class DocumentMetaSchema(BaseModel):
    title: str = ""
    regulation_type: str = ""
    regulation_number: str = ""
    regulation_year: str = ""
    about: str = ""
    enacted_date: str = ""
    promulgated_date: str = ""
    lembaran_negara: str = ""
    signatories: list[str] = Field(default_factory=list)


class ScannedPageExtractionSchema(BaseModel):
    clean_markdown_text: str = Field(
        description="Complete, faithful Indonesian legal transcription in clean Markdown preserving BAB, Pasal, Ayat (1), Huruf a., tables, and promulgation blocks without OCR typos."
    )
    page_summary: str = Field(
        description="1-2 sentence Bahasa Indonesia summary of what this scanned page contains (both legal articles and visual features)."
    )
    visual_elements: list[ExtractedVisualSchema] = Field(default_factory=list)
    document_metadata: DocumentMetaSchema = Field(default_factory=DocumentMetaSchema)


PAGE_EXTRACTION_INSTRUCTION = """Anda adalah sistem Vision-OCR Hukum Indonesia tingkat tinggi.
Periksa gambar halaman pindaian (scan) peraturan perundang-undangan Indonesia ini dengan saksama.

Tugas Anda:
1. Transkripsikan SELURUH teks hukum pada halaman ini secara utuh, akurat, dan berurutan dalam format Markdown bersih (`clean_markdown_text`). Perbaiki salah baca OCR bawaan (misalnya 'tclah' -> 'telah', 'negLrmasi' -> 'negara dan reformasi', 'bcrz' -> 'berlaku'), pertahankan struktur `Menimbang`, `Mengingat`, `BAB`, `Bagian`, `Pasal X`, `(1)`, `a.`, serta blok pengesahan/pengundangan. Jika terdapat tabel, tulis ulang dalam tabel Markdown yang rapi.
2. Deteksi SEMUA elemen visual non-paragraf atau penanda otentisitas fisik di halaman ini ke dalam `visual_elements`, seperti:
   - `garuda_emblem`: Lambang Negara Garuda Pancasila di kepala dokumen Presiden/Negara.
   - `letterhead`: Kop resmi "PRESIDEN REPUBLIK INDONESIA" atau judul peraturan di halaman pertama.
   - `table`: Tabel lampiran, matriks, atau kolom terstruktur.
   - `diagram_flowchart`: Bagan alir, skema, atau ilustrasi.
   - `signature_block`: Blok tanda tangan pejabat (nama pejabat, jabatan, tanda tangan tinta/ketik `ttd.`).
   - `official_stamp`: Cap basah / stempel bundar instansi (mis. Sekretariat Kabinet / Kementerian).
   - `salinan_seal`: Pernyataan & pengesahan "Salinan sesuai dengan aslinya".
   Berikan koordinat kotak pembatas ternormalisasi `0..1000` (`ymin`, `xmin`, `ymax`, `xmax`) untuk setiap elemen visual.
3. Isi `document_metadata` apabila informasi tersebut tampak pada halaman ini (jenis peraturan, nomor, tahun, tentang, tanggal ditetapkan/diundangkan, nomor Lembaran Negara, dan daftar pejabat penandatangan).
"""


def _schema_to_result(
    parsed: ScannedPageExtractionSchema,
    page_number: int,
) -> VlmPageExtractionResult:
    visuals: list[VisualElement] = []
    for item in parsed.visual_elements:
        cat: VisualCategory = (
            item.category if item.category in VALID_VISUAL_CATEGORIES else "marginal_layout"  # type: ignore[assignment]
        )
        bbox = None
        if item.ymax > item.ymin and item.xmax > item.xmin:
            bbox = BoundingBox(
                ymin=item.ymin,
                xmin=item.xmin,
                ymax=item.ymax,
                xmax=item.xmax,
            ).clamp()
        visuals.append(
            VisualElement(
                element_id=generate_uuidv7(),
                page_number=page_number,
                category=cat,
                label=item.label.strip() or cat,
                description=item.description.strip(),
                extracted_text=item.extracted_text.strip(),
                bbox=bbox,
                confidence=0.95,
            )
        )
    return VlmPageExtractionResult(
        clean_markdown_text=parsed.clean_markdown_text.strip(),
        page_summary=parsed.page_summary.strip(),
        visual_elements=visuals,
        document_metadata=parsed.document_metadata.model_dump(),
        extraction_method="vlm_vision",
    )


def _parse_json_loosely(raw_text: str) -> dict[str, object]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines:
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


class GeminiMultimodalAdapter:
    """Native Google GenAI SDK adapter for Gemini Vision + LLM + Multimodal Embeddings."""

    def __init__(self, settings: AppSettings) -> None:
        self._api_key = settings.gemini_api_key
        self._llm_model = settings.gemini_llm_model
        self._vision_model = settings.gemini_vision_model
        self._fallback_model = settings.gemini_fallback_model
        self._embedding_model = settings.gemini_embedding_model
        self._embedding_dim = settings.gemini_embedding_dim
        self._client = genai.Client(api_key=self._api_key) if self._api_key else None
        self._embed_sem = asyncio.Semaphore(2)
        self._llm_sem = asyncio.Semaphore(4)

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def llm_model_name(self) -> str:
        return self._llm_model

    @property
    def vision_model_name(self) -> str:
        return self._vision_model

    @property
    def embedding_model_name(self) -> str:
        return self._embedding_model

    @property
    def embedding_dim(self) -> int:
        return self._embedding_dim

    def is_configured(self) -> bool:
        return bool(self._api_key and self._client is not None)

    async def extract_scanned_page(
        self,
        page_input: RasterizedPageInput,
        total_pages: int,
    ) -> VlmPageExtractionResult:
        if not self._client:
            raise RuntimeError("Gemini client is not configured (missing GEMINI_API_KEY).")

        prompt = (
            f"{PAGE_EXTRACTION_INSTRUCTION}\n\n"
            f"Konteks Halaman: Halaman {page_input.page_number} dari {total_pages}.\n"
            f"Skor Derau OCR Bawaan PDF: {page_input.ocr_noise_score:.2f}.\n"
            "Petunjuk teks OCR mentah bawaan (mungkin rusak/tidak lengkap — verifikasi langsung dari citra!):\n"
            f"<noisy_embedded_ocr_hint>\n{page_input.raw_embedded_ocr[:2500]}\n</noisy_embedded_ocr_hint>"
        )

        img_bytes = page_input.image_abs_path.read_bytes()
        image_part = types.Part.from_bytes(data=img_bytes, mime_type="image/png")

        last_err: Exception | None = None
        candidate_models = [self._vision_model]
        if self._fallback_model and self._fallback_model != self._vision_model:
            candidate_models.extend([self._fallback_model, self._fallback_model])
        else:
            candidate_models.extend([self._vision_model, self._vision_model])

        for attempt, active_model in enumerate(candidate_models):
            try:
                async with self._llm_sem:
                    resp = await self._client.aio.models.generate_content(
                        model=active_model,
                        contents=[image_part, prompt],
                        config=types.GenerateContentConfig(
                            temperature=0.1,
                            response_mime_type="application/json",
                            response_schema=ScannedPageExtractionSchema,
                        ),
                    )
                raw_json = _parse_json_loosely(resp.text or "{}")
                validated = ScannedPageExtractionSchema.model_validate(raw_json)
                return _schema_to_result(validated, page_input.page_number)
            except Exception as exc:
                last_err = exc
                log_event(
                    "WARN",
                    "gemini_page_extract_retry",
                    page=page_input.page_number,
                    model=active_model,
                    attempt=attempt + 1,
                    error=str(exc),
                )
                await asyncio.sleep(1.0 * (attempt + 1))

        log_event(
            "ERROR",
            "gemini_page_extract_fallback",
            page=page_input.page_number,
            error=str(last_err),
        )
        return VlmPageExtractionResult(
            clean_markdown_text=page_input.raw_embedded_ocr,
            page_summary=f"Halaman {page_input.page_number} (fallback OCR bawaan karena gangguan VLM).",
            visual_elements=[],
            document_metadata={},
            extraction_method="embedded_ocr_fallback",
        )

    async def generate_grounded_answer(
        self,
        system_prompt: str,
        framed_prompt: str,
        page_image_paths: list[Path] | None = None,
    ) -> str:
        if not self._client:
            raise RuntimeError("Gemini client is not configured.")

        contents: list[object] = []
        if page_image_paths:
            for p in page_image_paths:
                if p.is_file():
                    contents.append(
                        types.Part.from_bytes(data=p.read_bytes(), mime_type="image/png")
                    )
        contents.append(framed_prompt)

        primary = self._vision_model if page_image_paths else self._llm_model
        models_to_try = [primary]
        if self._fallback_model and self._fallback_model != primary:
            models_to_try.append(self._fallback_model)

        last_err: Exception | None = None
        for attempt in range(2):
            for active_model in models_to_try:
                try:
                    async with self._llm_sem:
                        resp = await self._client.aio.models.generate_content(
                            model=active_model,
                            contents=contents,
                            config=types.GenerateContentConfig(
                                system_instruction=system_prompt,
                                temperature=0.15,
                                max_output_tokens=2048,
                            ),
                        )
                    return (resp.text or "").strip()
                except Exception as exc:
                    last_err = exc
                    log_event(
                        "WARN",
                        "gemini_answer_failover",
                        model=active_model,
                        attempt=attempt + 1,
                        error=str(exc),
                    )
            await asyncio.sleep(1.5 * (attempt + 1))
        raise RuntimeError(f"All Gemini models failed: {last_err}")

    async def complete_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        history_messages: list[dict[str, str]] | None = None,
    ) -> str:
        if not self._client:
            raise RuntimeError("Gemini client is not configured.")

        joined_parts: list[str] = []
        if history_messages:
            for msg in history_messages[-6:]:
                role = msg.get("role", "user")
                content = msg.get("content", "")
                if content:
                    joined_parts.append(f"[{role}]: {content}")
        joined_parts.append(prompt)

        cfg = types.GenerateContentConfig(
            system_instruction=system_prompt if system_prompt else None,
            temperature=0.1,
            max_output_tokens=2048,
        )
        models_to_try = [self._llm_model]
        if self._fallback_model and self._fallback_model != self._llm_model:
            models_to_try.append(self._fallback_model)

        last_err: Exception | None = None
        for active_model in models_to_try:
            try:
                async with self._llm_sem:
                    resp = await self._client.aio.models.generate_content(
                        model=active_model,
                        contents="\n\n".join(joined_parts),
                        config=cfg,
                    )
                return (resp.text or "").strip()
            except Exception as exc:
                last_err = exc
                log_event("WARN", "gemini_complete_failover", model=active_model, error=str(exc))
        raise RuntimeError(f"All Gemini models failed: {last_err}")

    async def embed_texts(
        self,
        texts: list[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[list[float]]:
        if not self._client:
            raise RuntimeError("Gemini client is not configured.")
        if not texts:
            return []

        batch_size = 32
        all_vecs: list[list[float]] = []
        async with self._embed_sem:
            for idx in range(0, len(texts), batch_size):
                batch = [t if t.strip() else " " for t in texts[idx : idx + batch_size]]
                content_items = [
                    types.Content(parts=[types.Part.from_text(text=t)]) for t in batch
                ]
                resp = await self._client.aio.models.embed_content(
                    model=self._embedding_model,
                    contents=content_items,
                    config=types.EmbedContentConfig(
                        output_dimensionality=self._embedding_dim,
                        task_type=task_type,
                    ),
                )
                embs = resp.embeddings or []
                if len(embs) != len(batch):
                    raise RuntimeError(
                        f"Embedding count mismatch: expected {len(batch)}, got {len(embs)}"
                    )
                for emb in embs:
                    all_vecs.append(_l2_normalize(list(emb.values or [])))
        return all_vecs

    async def embed_image(
        self,
        image_path: Path,
        caption_fallback: str = "",
    ) -> list[float] | None:
        """Embed image (+ optional caption) directly in unified multimodal vector space via gemini-embedding-2."""
        if not self._client or not image_path.is_file():
            return None
        try:
            parts: list[types.Part] = [
                types.Part.from_bytes(data=image_path.read_bytes(), mime_type="image/png")
            ]
            if caption_fallback.strip():
                parts.append(types.Part.from_text(text=caption_fallback.strip()[:1200]))
            async with self._embed_sem:
                resp = await self._client.aio.models.embed_content(
                    model=self._embedding_model,
                    contents=[types.Content(parts=parts)],
                    config=types.EmbedContentConfig(
                        output_dimensionality=self._embedding_dim,
                    ),
                )
            if resp.embeddings and resp.embeddings[0].values:
                return _l2_normalize(list(resp.embeddings[0].values))
        except Exception as exc:
            log_event("WARN", "gemini_native_image_embed_fallback", error=str(exc))
            if caption_fallback.strip():
                vecs = await self.embed_texts([caption_fallback], task_type="RETRIEVAL_DOCUMENT")
                return vecs[0] if vecs else None
        return None


class OpenAICompatibleMultimodalAdapter:
    """
    OpenAI-Compatible Adapter supporting:
    - Local LiteLLM / vLLM / Ollama (`LLM_PROVIDER=local_openai`, including self-signed SSL)
    - OpenAI Direct (`LLM_PROVIDER=openai`)
    """

    def __init__(self, settings: AppSettings, mode: Literal["local_openai", "openai"]) -> None:
        self._mode = mode
        if mode == "local_openai":
            self._base_url = settings.local_llm_base_url
            self._api_key = settings.local_llm_api_key
            self._llm_model = settings.local_llm_model
            self._vision_model = settings.local_vision_model
            self._embedding_model = settings.local_embedding_model
            self._embedding_dim = settings.local_embedding_dim
            self._verify_ssl = settings.local_llm_verify_ssl
        else:
            self._base_url = settings.openai_base_url
            self._api_key = settings.openai_api_key
            self._llm_model = settings.openai_llm_model
            self._vision_model = settings.openai_vision_model
            self._embedding_model = settings.openai_embedding_model
            self._embedding_dim = settings.openai_embedding_dim
            self._verify_ssl = True

        self._http_client = httpx.AsyncClient(verify=self._verify_ssl, timeout=180.0)
        self._client = (
            AsyncOpenAI(
                api_key=self._api_key,
                base_url=self._base_url,
                http_client=self._http_client,
                max_retries=3,
            )
            if self._api_key
            else None
        )
        self._embed_sem = asyncio.Semaphore(1)

    @property
    def provider_name(self) -> str:
        return self._mode

    @property
    def llm_model_name(self) -> str:
        return self._llm_model

    @property
    def vision_model_name(self) -> str:
        return self._vision_model

    @property
    def embedding_model_name(self) -> str:
        return self._embedding_model

    @property
    def embedding_dim(self) -> int:
        return self._embedding_dim

    def is_configured(self) -> bool:
        return bool(self._api_key and self._client is not None)

    @staticmethod
    def _encode_png_b64(img_path: Path, max_side: int = 1600) -> str:
        with Image.open(img_path) as img:
            w, h = img.size
            if max(w, h) > max_side:
                ratio = max_side / float(max(w, h))
                img = img.resize((int(w * ratio), int(h * ratio)))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return base64.b64encode(buf.getvalue()).decode("ascii")

    async def extract_scanned_page(
        self,
        page_input: RasterizedPageInput,
        total_pages: int,
    ) -> VlmPageExtractionResult:
        if not self._client:
            raise RuntimeError(f"{self._mode} client is not configured.")

        b64 = self._encode_png_b64(page_input.image_abs_path)
        schema_json = json.dumps(ScannedPageExtractionSchema.model_json_schema(), ensure_ascii=False)
        user_text = (
            f"{PAGE_EXTRACTION_INSTRUCTION}\n\n"
            f"Halaman {page_input.page_number} dari {total_pages}.\n"
            f"Kembalikan HANYA objek JSON valid sesuai skema berikut:\n{schema_json}\n\n"
            f"Petunjuk OCR bawaan:\n{page_input.raw_embedded_ocr[:2000]}"
        )

        try:
            resp = await self._client.chat.completions.create(
                model=self._vision_model,
                temperature=0.1,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_text},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/png;base64,{b64}"},
                            },
                        ],
                    }
                ],
            )
            content = resp.choices[0].message.content or "{}"
            parsed = ScannedPageExtractionSchema.model_validate(_parse_json_loosely(content))
            return _schema_to_result(parsed, page_input.page_number)
        except Exception as exc:
            log_event(
                "WARN",
                "openai_compat_vision_fallback",
                provider=self._mode,
                page=page_input.page_number,
                error=str(exc),
            )
            return VlmPageExtractionResult(
                clean_markdown_text=page_input.raw_embedded_ocr,
                page_summary=f"Halaman {page_input.page_number} (fallback embedded OCR).",
                visual_elements=[],
                document_metadata={},
                extraction_method="embedded_ocr_fallback",
            )

    async def generate_grounded_answer(
        self,
        system_prompt: str,
        framed_prompt: str,
        page_image_paths: list[Path] | None = None,
    ) -> str:
        if not self._client:
            raise RuntimeError(f"{self._mode} client is not configured.")

        if page_image_paths:
            user_parts: list[dict[str, object]] = [{"type": "text", "text": framed_prompt}]
            for p in page_image_paths:
                if p.is_file():
                    b64 = self._encode_png_b64(p)
                    user_parts.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{b64}"},
                        }
                    )
            try:
                resp = await self._client.chat.completions.create(
                    model=self._vision_model,
                    temperature=0.15,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_parts},  # type: ignore[typeddict-item]
                    ],
                )
                return (resp.choices[0].message.content or "").strip()
            except Exception as exc:
                log_event("WARN", "vlm_answer_fallback_to_text_llm", error=str(exc))

        return await self.complete_text(framed_prompt, system_prompt=system_prompt)

    async def complete_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        history_messages: list[dict[str, str]] | None = None,
    ) -> str:
        if not self._client:
            raise RuntimeError(f"{self._mode} client is not configured.")

        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        if history_messages:
            for msg in history_messages[-6:]:
                if msg.get("content"):
                    messages.append(
                        {"role": msg.get("role", "user"), "content": msg["content"]}
                    )
        messages.append({"role": "user", "content": prompt})

        resp = await self._client.chat.completions.create(
            model=self._llm_model,
            temperature=0.1,
            messages=messages,  # type: ignore[arg-type]
        )
        return (resp.choices[0].message.content or "").strip()

    async def embed_texts(
        self,
        texts: list[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[list[float]]:
        if not self._client:
            raise RuntimeError(f"{self._mode} client is not configured.")
        if not texts:
            return []

        chunk_size = 8
        all_embeddings: list[list[float]] = []
        async with self._embed_sem:
            for i in range(0, len(texts), chunk_size):
                batch = [t if t.strip() else " " for t in texts[i : i + chunk_size]]
                resp = await self._client.embeddings.create(
                    model=self._embedding_model,
                    input=batch,
                )
                all_embeddings.extend([_l2_normalize(list(d.embedding)) for d in resp.data])
                if len(texts) > chunk_size:
                    await asyncio.sleep(0.1)
        return all_embeddings

    async def embed_image(
        self,
        image_path: Path,
        caption_fallback: str = "",
    ) -> list[float] | None:
        """OpenAI-compatible text-only embedding endpoints embed the VLM caption representation."""
        if not caption_fallback.strip():
            return None
        vecs = await self.embed_texts([caption_fallback])
        return vecs[0] if vecs else None


def create_multimodal_provider(settings: AppSettings) -> MultimodalModelPort:
    if settings.llm_provider == "local_openai":
        return OpenAICompatibleMultimodalAdapter(settings, mode="local_openai")
    if settings.llm_provider == "openai":
        return OpenAICompatibleMultimodalAdapter(settings, mode="openai")
    return GeminiMultimodalAdapter(settings)
