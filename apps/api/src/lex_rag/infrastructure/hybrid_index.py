"""
Principled Tri-Modal Hybrid Index using Reciprocal Rank Fusion (RRF, k=60) with ZERO hardcoded intent lists:

Channel 1 — LightRAG Structured Knowledge Graph + Vector (`aquery_data` with `file_paths` provenance)
Channel 2 — Native Multimodal Dense Vector Index (text chunks + native image embeddings via gemini-embedding-2)
Channel 3 — Okapi BM25 Lexical Index (exact Indonesian statutory clauses & identifiers)
"""

from __future__ import annotations

import asyncio
import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Literal

import networkx as nx
import numpy as np
from lightrag import LightRAG, QueryParam
from lightrag.kg.shared_storage import initialize_pipeline_status
from lightrag.utils import EmbeddingFunc

from lex_rag.application.ports import (
    DocumentRepositoryPort,
    MultimodalModelPort,
    RetrievedContextHit,
)
from lex_rag.domain.entities import (
    DocumentStatus,
    LegalClauseChunk,
    LegalDocument,
    VisualElement,
)
from lex_rag.infrastructure.observability import log_event

RE_TOKEN = re.compile(r"[0-9a-zA-Z]+")
RE_FILE_PATH_CHUNK = re.compile(r"chunk:([0-9a-fA-F\-]+)")
RE_FILE_PATH_PAGE = re.compile(r"doc:([^|]+)\|page:(\d+)")

RRF_K = 60.0


def _tokenize(text: str) -> list[str]:
    return [tok.lower() for tok in RE_TOKEN.findall(text)]


class LightRagHybridIndexAdapter:
    """
    Combines:
    1. LightRAG 1.4.x (`ainsert` with structured `file_paths`/`ids` + `aquery_data` structured retrieval)
    2. Persisted Multimodal Dense Vector Store (`chunk_vectors.npz` containing L2-normalized text & image vectors)
    3. Okapi BM25 Lexical Scorer
    Fused cleanly via Reciprocal Rank Fusion (RRF) with zero hardcoded intent heuristics.
    """

    def __init__(
        self,
        lightrag_root_dir: Path,
        repository: DocumentRepositoryPort,
        model: MultimodalModelPort,
        enable_lightrag_kg: bool = True,
    ) -> None:
        self._root_dir = lightrag_root_dir
        self._repo = repository
        self._model = model
        self._enable_kg = enable_lightrag_kg
        self._rag: LightRAG | None = None
        self._init_lock = asyncio.Lock()

    @property
    def active_working_dir(self) -> Path:
        folder = f"{self._model.provider_name}_{self._model.embedding_dim}"
        path = self._root_dir / folder
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def _vector_store_path(self) -> Path:
        return self.active_working_dir / "multimodal_chunk_vectors.npz"

    @property
    def _vector_meta_path(self) -> Path:
        return self.active_working_dir / "multimodal_chunk_ids.json"

    async def _ensure_lightrag(self) -> LightRAG | None:
        if not self._enable_kg or not self._model.is_configured():
            return None
        async with self._init_lock:
            if self._rag is not None:
                return self._rag

            async def _llm_bridge(
                prompt: str,
                system_prompt: str | None = None,
                history_messages: list[dict[str, str]] | None = None,
                **kwargs: object,
            ) -> str:
                return await self._model.complete_text(
                    prompt=prompt,
                    system_prompt=system_prompt,
                    history_messages=history_messages,
                )

            async def _embed_bridge(texts: list[str]) -> np.ndarray:
                vecs = await self._model.embed_texts(texts, task_type="RETRIEVAL_DOCUMENT")
                return np.array(vecs, dtype=np.float32)

            rag = LightRAG(
                working_dir=str(self.active_working_dir),
                llm_model_func=_llm_bridge,
                embedding_func=EmbeddingFunc(
                    embedding_dim=self._model.embedding_dim,
                    max_token_size=8192,
                    func=_embed_bridge,
                ),
                llm_model_max_async=3,
                embedding_func_max_async=2,
            )
            await rag.initialize_storages()
            await initialize_pipeline_status()
            self._rag = rag
            return self._rag

    def _load_dense_vectors(self) -> dict[str, np.ndarray]:
        if not self._vector_store_path.is_file() or not self._vector_meta_path.is_file():
            return {}
        try:
            ids: list[str] = json.loads(self._vector_meta_path.read_text(encoding="utf-8"))
            data = np.load(self._vector_store_path)
            matrix = data["vectors"]
            return {cid: matrix[idx] for idx, cid in enumerate(ids) if idx < len(matrix)}
        except Exception as exc:
            log_event("WARN", "dense_vector_cache_load_failed", error=str(exc))
            return {}

    def _save_dense_vectors(self, store: dict[str, np.ndarray]) -> None:
        if not store:
            return
        ids = list(store.keys())
        matrix = np.stack([store[k] for k in ids], axis=0).astype(np.float32)
        tmp_ids = self._vector_meta_path.with_suffix(".json.tmp")
        tmp_ids.write_text(json.dumps(ids), encoding="utf-8")
        np.savez_compressed(self._vector_store_path, vectors=matrix)
        tmp_ids.replace(self._vector_meta_path)

    async def index_document(self, document: LegalDocument) -> None:
        if not document.chunks:
            return

        # 1. Build Native Multimodal Dense Vectors (Text clauses + Native Image Embeddings for visual artifacts)
        if self._model.is_configured():
            await self._index_multimodal_dense_vectors(document)

        # 2. Index into LightRAG Knowledge Graph with explicit `file_paths` & `ids` provenance
        rag = await self._ensure_lightrag()
        if rag is None:
            return

        page_img_map = {p.page_number: p.image_rel_path for p in document.pages}
        inputs: list[str] = []
        ids: list[str] = []
        file_paths: list[str] = []

        # Group chunks per page so LightRAG preserves cross-clause page context AND exact provenance
        by_page: dict[int, list[LegalClauseChunk]] = {}
        for chunk in document.chunks:
            by_page.setdefault(chunk.page_number, []).append(chunk)

        for page_num in sorted(by_page.keys()):
            page_chunks = by_page[page_num]
            img_rel = page_img_map.get(page_num, "")
            chunk_ids_tag = ",".join(f"chunk:{c.chunk_id}" for c in page_chunks)
            lines = [
                f"Document: {document.title or document.filename} | Page: {page_num}",
                f"Image Path: {img_rel}",
            ]
            for c in page_chunks:
                lines.append(f"\n[{c.citation_label} | {c.clause_type}]\n{c.text}")
            inputs.append("\n".join(lines))
            ids.append(f"{document.doc_id}-p{page_num:03d}")
            file_paths.append(f"doc:{document.doc_id}|page:{page_num}|{chunk_ids_tag}")

        log_event(
            "INFO",
            "lightrag_indexing_start",
            doc_id=document.doc_id,
            pages=len(inputs),
            total_chunks=len(document.chunks),
        )
        await rag.ainsert(inputs, ids=ids, file_paths=file_paths)
        log_event("INFO", "lightrag_indexing_complete", doc_id=document.doc_id)

    async def _index_multimodal_dense_vectors(self, document: LegalDocument) -> None:
        store = self._load_dense_vectors()
        page_vis_map: dict[str, VisualElement] = {
            v.element_id: v for p in document.pages for v in p.visual_elements
        }
        page_img_map = {p.page_number: p.image_rel_path for p in document.pages}

        text_chunks: list[LegalClauseChunk] = []
        visual_chunks: list[LegalClauseChunk] = []
        for chunk in document.chunks:
            if chunk.clause_type == "visual_artifact":
                visual_chunks.append(chunk)
            else:
                text_chunks.append(chunk)

        if text_chunks:
            payloads = [f"{c.citation_label}\n{c.text}" for c in text_chunks]
            vecs = await self._model.embed_texts(payloads, task_type="RETRIEVAL_DOCUMENT")
            for chunk, vec in zip(text_chunks, vecs, strict=False):
                if vec:
                    store[chunk.chunk_id] = np.array(vec, dtype=np.float32)

        for vchunk in visual_chunks:
            target_rel = page_img_map.get(vchunk.page_number, "")
            if vchunk.visual_element_ids:
                vis = page_vis_map.get(vchunk.visual_element_ids[0])
                if vis and vis.crop_rel_path:
                    target_rel = vis.crop_rel_path
            abs_img = self._repo.resolve_asset_path(target_rel) if target_rel else None
            caption = f"{vchunk.citation_label}\n{vchunk.text}"
            vec_opt: list[float] | None = None
            if abs_img and abs_img.is_file():
                vec_opt = await self._model.embed_image(abs_img, caption_fallback=caption)
            if not vec_opt:
                fallback_vecs = await self._model.embed_texts(
                    [caption], task_type="RETRIEVAL_DOCUMENT"
                )
                vec_opt = fallback_vecs[0] if fallback_vecs else None
            if vec_opt:
                store[vchunk.chunk_id] = np.array(vec_opt, dtype=np.float32)

        self._save_dense_vectors(store)

    async def search(
        self,
        query: str,
        mode: Literal["hybrid", "local", "global", "naive"] = "hybrid",
        top_k: int = 6,
        doc_id_filter: str | None = None,
    ) -> tuple[list[RetrievedContextHit], str]:
        docs = [
            d
            for d in self._repo.list_all()
            if d.status == DocumentStatus.READY
            and (doc_id_filter is None or d.doc_id == doc_id_filter)
        ]
        if not docs:
            return [], ""

        # Build flat lookup maps of all candidate chunks
        chunk_meta: dict[str, tuple[LegalDocument, LegalClauseChunk, tuple[VisualElement, ...], str]] = {}
        page_to_chunks: dict[tuple[str, int], list[str]] = {}
        for doc in docs:
            page_vis_map = {p.page_number: p.visual_elements for p in doc.pages}
            page_img_map = {p.page_number: p.image_rel_path for p in doc.pages}
            for chunk in doc.chunks:
                p_vis = page_vis_map.get(chunk.page_number, ())
                if chunk.clause_type == "visual_artifact" and chunk.visual_element_ids:
                    allow = set(chunk.visual_element_ids)
                    matched_vis = tuple(v for v in p_vis if v.element_id in allow) or p_vis
                else:
                    matched_vis = p_vis
                chunk_meta[chunk.chunk_id] = (
                    doc,
                    chunk,
                    matched_vis,
                    page_img_map.get(chunk.page_number, ""),
                )
                page_to_chunks.setdefault((doc.doc_id, chunk.page_number), []).append(chunk.chunk_id)

        if not chunk_meta:
            return [], ""

        # Execute independent retrieval channels in parallel
        graph_task = self._retrieve_lightrag_structured(query, mode, top_k, page_to_chunks)
        dense_task = self._retrieve_multimodal_dense(query, list(chunk_meta.keys()))
        graph_ranked, graph_context = await graph_task
        dense_ranked = await dense_task
        bm25_ranked = self._retrieve_bm25_lexical(query, chunk_meta)

        # Principled Reciprocal Rank Fusion (RRF) across all 3 channels — ZERO hardcoded intent rules
        rrf_scores: dict[str, float] = {}
        dominant_channel: dict[
            str,
            Literal["rrf_multimodal_fusion", "lightrag_graph", "multimodal_dense", "lexical_bm25"],
        ] = {}
        channel_hits: dict[str, int] = Counter()

        channel_specs: list[
            tuple[
                Literal["lightrag_graph", "multimodal_dense", "lexical_bm25"],
                float,
                list[str],
            ]
        ] = [
            ("multimodal_dense", 1.5, dense_ranked),
            ("lexical_bm25", 1.2, bm25_ranked),
            ("lightrag_graph", 0.75, graph_ranked[: max(6, top_k)]),
        ]

        for ch_name, weight, ranked_ids in channel_specs:
            for rank_idx, cid in enumerate(ranked_ids[: max(25, top_k * 4)], start=1):
                if cid not in chunk_meta:
                    continue
                contrib = weight / (RRF_K + rank_idx)
                rrf_scores[cid] = rrf_scores.get(cid, 0.0) + contrib
                channel_hits[cid] += 1
                if cid not in dominant_channel:
                    dominant_channel[cid] = ch_name

        # Fallback if all channels returned empty (e.g., query with out-of-vocabulary terms)
        if not rrf_scores:
            for idx, cid in enumerate(list(chunk_meta.keys())[:top_k], start=1):
                rrf_scores[cid] = 1.0 / (RRF_K + idx)
                dominant_channel[cid] = "lexical_bm25"

        sorted_cids = sorted(rrf_scores.keys(), key=lambda c: rrf_scores[c], reverse=True)

        # Page-level diversity cap: prevent a single multi-chunk page from monopolizing all top_k slots
        selected_cids: list[str] = []
        per_page_count: Counter[tuple[str, int]] = Counter()
        max_per_page = 2
        for cid in sorted_cids:
            doc_obj, ch_obj, _, _ = chunk_meta[cid]
            pkey = (doc_obj.doc_id, ch_obj.page_number)
            if per_page_count[pkey] >= max_per_page:
                continue
            per_page_count[pkey] += 1
            selected_cids.append(cid)
            if len(selected_cids) >= top_k:
                break

        hits: list[RetrievedContextHit] = []
        for cid in selected_cids:
            doc, chunk, matched_vis, img_rel = chunk_meta[cid]
            ch_label: Literal[
                "rrf_multimodal_fusion", "lightrag_graph", "multimodal_dense", "lexical_bm25"
            ] = (
                "rrf_multimodal_fusion"
                if channel_hits[cid] >= 2
                else dominant_channel.get(cid, "lexical_bm25")
            )
            hits.append(
                RetrievedContextHit(
                    chunk_id=chunk.chunk_id,
                    doc_id=doc.doc_id,
                    doc_title=doc.title or doc.filename,
                    page_number=chunk.page_number,
                    clause_type=chunk.clause_type,
                    citation_label=chunk.citation_label,
                    pasal=chunk.pasal,
                    text=chunk.text,
                    score=rrf_scores[cid],
                    page_image_rel_path=img_rel,
                    visual_elements=matched_vis,
                    source_channel=ch_label,
                )
            )
        return hits, graph_context

    async def _retrieve_lightrag_structured(
        self,
        query: str,
        mode: Literal["hybrid", "local", "global", "naive"],
        top_k: int,
        page_to_chunks: dict[tuple[str, int], list[str]],
    ) -> tuple[list[str], str]:
        rag = await self._ensure_lightrag()
        if rag is None:
            return [], ""

        try:
            payload = await rag.aquery_data(
                query,
                param=QueryParam(
                    mode=mode,
                    top_k=max(10, top_k * 2),
                    chunk_top_k=max(8, top_k * 2),
                    enable_rerank=False,
                ),
            )
        except Exception as exc:
            log_event("WARN", "lightrag_aquery_data_failed", error=str(exc))
            return [], ""

        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            return [], ""

        ranked_cids: list[str] = []
        seen: set[str] = set()

        def _extract_cids_from_fp(fp: str) -> None:
            explicit = RE_FILE_PATH_CHUNK.findall(fp)
            for cid in explicit:
                if cid not in seen:
                    seen.add(cid)
                    ranked_cids.append(cid)
            if not explicit:
                m = RE_FILE_PATH_PAGE.search(fp)
                if m:
                    for cid in page_to_chunks.get((m.group(1), int(m.group(2))), []):
                        if cid not in seen:
                            seen.add(cid)
                            ranked_cids.append(cid)

        for ch in data.get("chunks", []) or []:
            if isinstance(ch, dict) and isinstance(ch.get("file_path"), str):
                _extract_cids_from_fp(ch["file_path"])
        # Only pull entity file_paths if chunk retrieval returned fewer than top_k items
        if len(ranked_cids) < top_k:
            for ent in data.get("entities", []) or []:
                if isinstance(ent, dict) and isinstance(ent.get("file_path"), str):
                    _extract_cids_from_fp(ent["file_path"])

        # Format clean structured Knowledge Graph summary for prompt grounding
        kg_lines: list[str] = []
        entities = data.get("entities", []) or []
        rels = data.get("relationships", []) or []
        if entities:
            kg_lines.append("Entitas Graf Terkait:")
            for e in entities[:10]:
                if isinstance(e, dict):
                    kg_lines.append(
                        f"- {e.get('entity_name', '')} ({e.get('entity_type', 'ENTITY')}): "
                        f"{str(e.get('description', ''))[:200]}"
                    )
        if rels:
            kg_lines.append("\nRelasi Lintas-Pasal / Dokumen:")
            for r in rels[:10]:
                if isinstance(r, dict):
                    kg_lines.append(
                        f"- {r.get('src_id', '')} -> {r.get('tgt_id', '')} "
                        f"[{r.get('keywords', '')}]: {str(r.get('description', ''))[:180]}"
                    )
        return ranked_cids, "\n".join(kg_lines)

    async def _retrieve_multimodal_dense(
        self,
        query: str,
        candidate_ids: list[str],
    ) -> list[str]:
        if not self._model.is_configured():
            return []
        store = self._load_dense_vectors()
        valid_ids = [cid for cid in candidate_ids if cid in store]
        if not valid_ids:
            return []
        try:
            q_vecs = await self._model.embed_texts([query], task_type="RETRIEVAL_QUERY")
            if not q_vecs:
                return []
            q_vec = np.array(q_vecs[0], dtype=np.float32)
            mat = np.stack([store[cid] for cid in valid_ids], axis=0)
            if mat.shape[1] != q_vec.shape[0]:
                return []
            sims = mat @ q_vec
            order = np.argsort(-sims)
            return [valid_ids[int(i)] for i in order if float(sims[int(i)]) > 0.0]
        except Exception as exc:
            log_event("WARN", "multimodal_dense_search_failed", error=str(exc))
            return []

    @staticmethod
    def _retrieve_bm25_lexical(
        query: str,
        chunk_meta: dict[str, tuple[LegalDocument, LegalClauseChunk, tuple[VisualElement, ...], str]],
    ) -> list[str]:
        q_tokens = _tokenize(query)
        if not q_tokens:
            return []

        tokenized_docs: list[tuple[str, list[str]]] = []
        df_counter: Counter[str] = Counter()
        for cid, (_, chunk, _, _) in chunk_meta.items():
            toks = _tokenize(f"{chunk.citation_label} {chunk.text}")
            tokenized_docs.append((cid, toks))
            for uniq in set(toks):
                df_counter[uniq] += 1

        n_docs = len(tokenized_docs)
        avg_dl = sum(len(t) for _, t in tokenized_docs) / float(max(1, n_docs))
        k1, b = 1.5, 0.75

        scored: list[tuple[str, float]] = []
        for cid, toks in tokenized_docs:
            tf = Counter(toks)
            dl = max(1, len(toks))
            score = 0.0
            for qt in q_tokens:
                df = df_counter.get(qt, 0)
                if df == 0:
                    continue
                freq = tf.get(qt, 0)
                if freq > 0:
                    idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                    score += idf * ((freq * (k1 + 1.0)) / (freq + k1 * (1.0 - b + b * (dl / avg_dl))))
            if score > 0.0:
                scored.append((cid, score))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        return [cid for cid, _ in scored]

    def get_graph_summary(self, limit_nodes: int = 50) -> dict[str, object]:
        graphml_path = self.active_working_dir / "graph_chunk_entity_relation.graphml"
        if not graphml_path.is_file():
            return {"total_nodes": 0, "total_edges": 0, "nodes": [], "edges": []}

        try:
            graph = nx.read_graphml(graphml_path)
            total_nodes = graph.number_of_nodes()
            total_edges = graph.number_of_edges()

            degrees = sorted(graph.degree(), key=lambda pair: pair[1], reverse=True)[:limit_nodes]
            keep_ids = {node_id for node_id, _ in degrees}

            nodes_out: list[dict[str, object]] = []
            for node_id, deg in degrees:
                attrs = graph.nodes[node_id]
                nodes_out.append(
                    {
                        "id": str(node_id).strip('"'),
                        "entity_type": str(attrs.get("entity_type", "LEGAL_ENTITY")).strip('"'),
                        "description": str(attrs.get("description", "")).strip('"')[:260],
                        "degree": int(deg),
                    }
                )

            edges_out: list[dict[str, object]] = []
            for u, v, attrs in graph.edges(data=True):
                if u in keep_ids and v in keep_ids:
                    edges_out.append(
                        {
                            "source": str(u).strip('"'),
                            "target": str(v).strip('"'),
                            "keywords": str(attrs.get("keywords", "")).strip('"')[:120],
                            "description": str(attrs.get("description", "")).strip('"')[:220],
                        }
                    )
                    if len(edges_out) >= limit_nodes * 2:
                        break

            return {
                "total_nodes": total_nodes,
                "total_edges": total_edges,
                "nodes": nodes_out,
                "edges": edges_out,
            }
        except Exception as exc:
            log_event("WARN", "graphml_read_error", error=str(exc))
            return {"total_nodes": 0, "total_edges": 0, "nodes": [], "edges": []}
