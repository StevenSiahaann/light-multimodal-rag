# ADR 0003: Persistent Sliding-Window Chat Memory, Async Ingestion Jobs, & Model Failover

- **Status:** Accepted
- **Date:** 2026-12-03

## Context
1. Multi-page scanned PDF ingestion (14+ pages of 200 DPI rendering, parallel VLM extraction, and Knowledge Graph construction) can exceed standard HTTP proxy timeouts if executed synchronously.
2. Legal analysts ask multi-turn follow-up questions (e.g., *"What about Pasal 20?"* or *"Who signed that copy?"*) that lose context in stateless Q&A, while passing unbounded history causes context rot and token DoS (OWASP LLM04).
3. Managed LLM endpoints experience transient `503 UNAVAILABLE` / `429 RESOURCE_EXHAUSTED` spikes under burst load.

## Decision
1. **Asynchronous Ingestion Jobs (`202 Accepted` + `GET /api/v1/jobs/{job_id}`):**
   - Support `async_mode=true` on sample, upload, and URL ingestion endpoints, reporting live per-page stage transitions (`QUEUED -> EXTRACTING -> INDEXING -> READY | FAILED`) with scoped `Idempotency-Key` protection and atomic lock cleanup on failure.
2. **Server-Side Persistent Chat Memory (`GET/DELETE /api/v1/sessions`):**
   - Persist turns atomically per UUIDv7 session inside the durable storage volume.
   - Inject only a **6-turn sliding window** (capped at 420 chars per prior assistant summary) inside an isolated `<conversation_history>` XML block (OWASP LLM01/LLM04), paired with zero-extra-LLM **follow-up retrieval enrichment** for concise follow-up queries.
3. **Automatic Provider Model Failover:**
   - Configure `GEMINI_FALLBACK_MODEL` with exponential backoff retry so transient `503`/`429` errors fail over automatically between `gemini-3.5-flash` and `gemini-3.1-flash-lite` without dropping requests.

## Consequences
- Browser uploads never time out and provide real-time extraction progress.
- Multi-turn legal research survives page reloads and container restarts while bounding token cost and prompt-injection surface.
