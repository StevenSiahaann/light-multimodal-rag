"""Environment Configuration Loader supporting Gemini, Local LiteLLM/vLLM/Ollama, & OpenAI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

ProviderType = Literal["gemini", "local_openai", "openai"]

REPO_ROOT = Path(__file__).resolve().parents[5]


def _load_env_files() -> None:
    for candidate in (
        REPO_ROOT / ".env",
        REPO_ROOT / "apps" / "api" / ".env",
        Path.home() / ".env",
    ):
        if candidate.is_file():
            load_dotenv(candidate, override=False)


@dataclass(frozen=True, slots=True)
class AppSettings:
    app_env: str
    api_host: str
    api_port: int
    cors_origins: tuple[str, ...]
    max_upload_mb: int
    allowed_download_hosts: tuple[str, ...]
    log_level: str

    llm_provider: ProviderType

    # Gemini
    gemini_api_key: str
    gemini_llm_model: str
    gemini_vision_model: str
    gemini_fallback_model: str
    gemini_embedding_model: str
    gemini_embedding_dim: int

    # Local OpenAI-compatible (LiteLLM / vLLM / Ollama)
    local_llm_base_url: str
    local_llm_api_key: str
    local_llm_model: str
    local_vision_model: str
    local_embedding_model: str
    local_embedding_dim: int
    local_llm_verify_ssl: bool

    # OpenAI Direct
    openai_api_key: str
    openai_base_url: str
    openai_llm_model: str
    openai_vision_model: str
    openai_embedding_model: str
    openai_embedding_dim: int

    # Pipeline & Storage
    parser_mode: str
    render_dpi: int
    max_concurrent_pages: int
    data_dir: Path
    sample_pdf_path: Path
    storage_dir: Path
    lightrag_dir: Path
    pages_dir: Path


def _resolve_path(raw: str) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p
    return (REPO_ROOT / p).resolve()


def load_settings() -> AppSettings:
    _load_env_files()

    provider_raw = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    if provider_raw not in ("gemini", "local_openai", "openai"):
        provider_raw = "gemini"

    gemini_key = (
        os.getenv("GEMINI_API_KEY", "").strip()
        or os.getenv("GOOGLE_API_KEY", "").strip()
    )
    if gemini_key == "your-gemini-api-key-here":
        gemini_key = ""

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key == "your-openai-api-key-here":
        openai_key = ""

    web_port = int(os.getenv("WEB_PORT", "5175"))
    default_cors = f"http://localhost:{web_port},http://127.0.0.1:{web_port}"
    origins = tuple(
        x.strip()
        for x in os.getenv("CORS_ORIGINS", default_cors).split(",")
        if x.strip()
    )
    allowed_hosts = tuple(
        x.strip().lower()
        for x in os.getenv(
            "ALLOWED_DOWNLOAD_HOSTS",
            "peraturan.bpk.go.id,jdih.setneg.go.id,peraturan.go.id",
        ).split(",")
        if x.strip()
    )

    storage_dir = _resolve_path(os.getenv("STORAGE_DIR", "./data/storage"))
    lightrag_dir = _resolve_path(
        os.getenv("LIGHTRAG_DIR", "./data/storage/lightrag")
    )
    pages_dir = _resolve_path(os.getenv("PAGES_DIR", "./data/storage/pages"))

    return AppSettings(
        app_env=os.getenv("APP_ENV", "development"),
        api_host=os.getenv("API_HOST", "0.0.0.0"),
        api_port=int(os.getenv("API_PORT", "8000")),
        cors_origins=origins,
        max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", "35")),
        allowed_download_hosts=allowed_hosts,
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        llm_provider=provider_raw,  # type: ignore[arg-type]
        gemini_api_key=gemini_key,
        gemini_llm_model=os.getenv("GEMINI_LLM_MODEL", "gemini-3.5-flash"),
        gemini_vision_model=os.getenv("GEMINI_VISION_MODEL", "gemini-3.5-flash"),
        gemini_fallback_model=os.getenv(
            "GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite"
        ),
        gemini_embedding_model=os.getenv(
            "GEMINI_EMBEDDING_MODEL", "gemini-embedding-2"
        ),
        gemini_embedding_dim=int(os.getenv("GEMINI_EMBEDDING_DIM", "768")),
        local_llm_base_url=os.getenv(
            "LOCAL_LLM_BASE_URL", "https://192.168.178.170:4000/v1"
        ),
        local_llm_api_key=os.getenv("LOCAL_LLM_API_KEY", "sk-local"),
        local_llm_model=os.getenv("LOCAL_LLM_MODEL", "llm-fast"),
        local_vision_model=os.getenv(
            "LOCAL_VISION_MODEL", "qwen2.5-vl-7b-instruct"
        ),
        local_embedding_model=os.getenv(
            "LOCAL_EMBEDDING_MODEL", "qwen3-embedding"
        ),
        local_embedding_dim=int(os.getenv("LOCAL_EMBEDDING_DIM", "1024")),
        local_llm_verify_ssl=os.getenv("LOCAL_LLM_VERIFY_SSL", "false").lower()
        in ("1", "true", "yes"),
        openai_api_key=openai_key,
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        openai_llm_model=os.getenv("OPENAI_LLM_MODEL", "gpt-4o-mini"),
        openai_vision_model=os.getenv("OPENAI_VISION_MODEL", "gpt-4o"),
        openai_embedding_model=os.getenv(
            "OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"
        ),
        openai_embedding_dim=int(os.getenv("OPENAI_EMBEDDING_DIM", "1536")),
        parser_mode=os.getenv("PARSER_MODE", "vlm_hybrid"),
        render_dpi=int(os.getenv("RENDER_DPI", "200")),
        max_concurrent_pages=int(os.getenv("MAX_CONCURRENT_PAGES", "3")),
        data_dir=_resolve_path(os.getenv("DATA_DIR", "./data")),
        sample_pdf_path=_resolve_path(
            os.getenv("SAMPLE_PDF_PATH", "./data/samples/Perpres_76_2013.pdf")
        ),
        storage_dir=storage_dir,
        lightrag_dir=lightrag_dir,
        pages_dir=pages_dir,
    )
