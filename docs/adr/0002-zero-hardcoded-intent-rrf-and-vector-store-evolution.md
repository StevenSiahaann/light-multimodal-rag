# ADR 0002: Zero-Hardcoded-Intent 3-Channel RRF & Right-Sized Vector Store Evolution

- **Status:** Accepted
- **Date:** 2026-12-03

## Context
Early prototypes often route visual vs. textual queries using hardcoded keyword lists (e.g., `{"garuda", "stempel", "signature"}`) and combine BM25 + cosine scores via arbitrary additive bonuses. That pattern is brittle across paraphrases, English/Indonesian code-switching, and new document types. Separately, forcing a multi-container vector database (Milvus + etcd + MinIO) for a local/single-node deployment adds heavy operational friction when corpora are under 50,000 chunks.

## Decision
1. **Replace Hardcoded Intent Routing with 3-Channel Reciprocal Rank Fusion (RRF, $k=60$):**
   - Fuse **Native Multimodal Dense Embeddings** (`gemini-embedding-2`, 768d unit-normalized text + cropped image PNGs in a unified vector space, $w=1.50$), **Okapi BM25** ($w=1.20$), and **LightRAG Structured Knowledge Graph (`aquery_data`)** ($w=0.75$) purely by rank position.
   - Apply a **page-level diversity cap** ($\le 2$ chunks per page) so multi-chunk pages do not crowd out other relevant pages, then attach the top-3 retrieved scanned page PNGs directly to the VLM (*RAG-Anything* `aquery_vlm_enhanced` pattern).
   - Enforce strict `list[types.Content]` batching for `gemini-embedding-2` (avoiding single-vector multimodal fusion on `list[str]`) with fail-fast vector count assertions and L2 unit normalization across all providers.
2. **Right-Sized Local Vector Storage Behind `HybridKnowledgeIndexPort`:**
   - Use lightweight persisted NumPy float32 matrices (`multimodal_chunk_vectors.npz`) + LightRAG's `NanoVectorDB` for single-node deployments (`< 50k` chunks, `< 2ms` exact dot-product scan, zero extra containers).
   - Keep the contract strictly behind `HybridKnowledgeIndexPort` so scaling past `100k+` chunks swaps cleanly to **PostgreSQL 16 + `pgvector` (HNSW)** or **Qdrant/Milvus** with zero domain changes.

## Consequences
- Visual and statutory queries achieve high recall across both Indonesian and English phrasing with zero brittle keyword lists.
- Local setup (`uv sync`) remains under 5 seconds while preserving a clean migration seam to distributed vector infrastructure.
