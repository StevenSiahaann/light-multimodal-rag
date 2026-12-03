"""Typed Domain Errors mapped deterministically to RFC 7807 HTTP responses."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DomainError:
    code: str
    title: str
    detail: str
    http_status: int = 400


class InvalidDocumentError(DomainError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            code="INVALID_DOCUMENT",
            title="Invalid Legal PDF Document",
            detail=detail,
            http_status=422,
        )


class UnsafeSourceUrlError(DomainError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            code="UNSAFE_SOURCE_URL",
            title="Blocked Source URL",
            detail=detail,
            http_status=422,
        )


class DocumentNotFoundError(DomainError):
    def __init__(self, doc_id: str) -> None:
        super().__init__(
            code="DOCUMENT_NOT_FOUND",
            title="Document Not Found",
            detail=f"Document '{doc_id}' does not exist in the legal repository.",
            http_status=404,
        )


class PageOutOfRangeError(DomainError):
    def __init__(self, doc_id: str, page_number: int, total_pages: int) -> None:
        super().__init__(
            code="PAGE_OUT_OF_RANGE",
            title="Page Out of Range",
            detail=f"Page {page_number} is out of bounds for document '{doc_id}' (1..{total_pages}).",
            http_status=404,
        )


class PromptInjectionDetectedError(DomainError):
    def __init__(self) -> None:
        super().__init__(
            code="PROMPT_INJECTION_BLOCKED",
            title="Unsafe Query Blocked",
            detail="Query contains instruction-override patterns disallowed by security policy (OWASP LLM01).",
            http_status=400,
        )


class ProviderConfigurationError(DomainError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            code="PROVIDER_NOT_CONFIGURED",
            title="LLM/Vision Provider Credentials Missing",
            detail=detail,
            http_status=503,
        )


class IdempotencyConflictError(DomainError):
    def __init__(self, detail: str, status: int = 409) -> None:
        super().__init__(
            code="IDEMPOTENCY_CONFLICT",
            title="Idempotency Conflict",
            detail=detail,
            http_status=status,
        )

