"""
Support Ticket RAG System Design (PostgreSQL + PGVector).

This module provides an implementation-ready blueprint covering:
1. Schema design
2. Embedding strategy
3. Chunking strategy
4. Retrieval pipeline (semantic + keyword hybrid)
5. Re-ranking pipeline
6. Prompt templates
7. Confidence calculation logic
8. Sample orchestration code
"""

from __future__ import annotations

import asyncio
import math
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Protocol

import asyncpg


# -----------------------------------------------------------------------------
# 1) SCHEMA DESIGN (DDL MIGRATION SNIPPET)
# -----------------------------------------------------------------------------


RAG_SCHEMA_SQL = """
-- Enable extension once at DB setup
CREATE EXTENSION IF NOT EXISTS vector;

-- Knowledge sources for support domain
CREATE TABLE IF NOT EXISTS rag_documents (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_type         VARCHAR(32) NOT NULL CHECK (source_type IN (
                            'HISTORICAL_TICKET',
                            'RCA_DOCUMENT',
                            'SOP',
                            'FAQ',
                            'APP_DOC'
                        )),
    source_id           VARCHAR(128) NOT NULL,
    title               TEXT,
    body                TEXT NOT NULL,
    language            VARCHAR(8) DEFAULT 'en',
    module              VARCHAR(64),
    issue_category      VARCHAR(64),
    severity            VARCHAR(16),
    proposal_number     VARCHAR(64),
    user_type           VARCHAR(64),
    metadata            JSONB DEFAULT '{}'::jsonb,
    is_active           BOOLEAN DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_type, source_id)
);

CREATE TABLE IF NOT EXISTS rag_chunks (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id         UUID NOT NULL REFERENCES rag_documents(id) ON DELETE CASCADE,
    chunk_index         INTEGER NOT NULL,
    chunk_text          TEXT NOT NULL,
    token_count         INTEGER,
    embedding_model     VARCHAR(128) NOT NULL,
    embedding_dim       INTEGER NOT NULL,
    embedding           vector(768),
    -- lexical search index support
    chunk_tsv           tsvector GENERATED ALWAYS AS (to_tsvector('simple', coalesce(chunk_text, ''))) STORED,
    -- citation support
    citation_label      TEXT,
    source_uri          TEXT,
    page_number         INTEGER,
    section_path        TEXT,
    char_start          INTEGER,
    char_end            INTEGER,
    metadata            JSONB DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (document_id, chunk_index)
);

-- Semantic ANN index
CREATE INDEX IF NOT EXISTS idx_rag_chunks_embedding_hnsw
    ON rag_chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- Hybrid lexical index
CREATE INDEX IF NOT EXISTS idx_rag_chunks_tsv ON rag_chunks USING GIN (chunk_tsv);

-- Metadata filters (fast path)
CREATE INDEX IF NOT EXISTS idx_rag_docs_source_type ON rag_documents(source_type);
CREATE INDEX IF NOT EXISTS idx_rag_docs_module ON rag_documents(module);
CREATE INDEX IF NOT EXISTS idx_rag_docs_issue_category ON rag_documents(issue_category);
CREATE INDEX IF NOT EXISTS idx_rag_docs_severity ON rag_documents(severity);
CREATE INDEX IF NOT EXISTS idx_rag_docs_user_type ON rag_documents(user_type);
CREATE INDEX IF NOT EXISTS idx_rag_docs_proposal_number ON rag_documents(proposal_number);
CREATE INDEX IF NOT EXISTS idx_rag_docs_metadata_gin ON rag_documents USING GIN (metadata);
CREATE INDEX IF NOT EXISTS idx_rag_chunks_metadata_gin ON rag_chunks USING GIN (metadata);

-- Retrieval audit / observability
CREATE TABLE IF NOT EXISTS rag_retrieval_log (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id          UUID NOT NULL,
    query_text          TEXT NOT NULL,
    semantic_k          INTEGER NOT NULL,
    lexical_k           INTEGER NOT NULL,
    fused_k             INTEGER NOT NULL,
    filters             JSONB DEFAULT '{}'::jsonb,
    top_chunk_ids       JSONB NOT NULL,
    top_scores          JSONB NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


# -----------------------------------------------------------------------------
# 2) EMBEDDING STRATEGY
# -----------------------------------------------------------------------------


class EmbeddingMode(str, Enum):
    SINGLE = "SINGLE"
    DUAL = "DUAL"


@dataclass
class EmbeddingConfig:
    model_name: str = "text-embedding-004"
    dimensions: int = 768
    mode: EmbeddingMode = EmbeddingMode.SINGLE
    normalize_vectors: bool = True
    batch_size: int = 64


class Embedder(Protocol):
    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        ...

    async def embed_query(self, query: str) -> list[float]:
        ...


# -----------------------------------------------------------------------------
# 3) CHUNKING STRATEGY
# -----------------------------------------------------------------------------


@dataclass
class ChunkingConfig:
    default_chunk_tokens: int = 320
    default_overlap_tokens: int = 60
    min_chunk_tokens: int = 80

    # Source-specific chunk sizing
    ticket_chunk_tokens: int = 220
    rca_chunk_tokens: int = 380
    sop_chunk_tokens: int = 420
    faq_chunk_tokens: int = 180
    app_doc_chunk_tokens: int = 450


def _estimate_tokens(text: str) -> int:
    # Lightweight token estimate for batching/chunking decisions.
    return max(1, len(text) // 4)


def _sentence_split(text: str) -> list[str]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    normalized = " ".join(lines)
    parts = re.split(r"(?<=[.!?])\s+", normalized)
    return [p.strip() for p in parts if p.strip()]


def chunk_text(source_type: str, text: str, cfg: ChunkingConfig) -> list[str]:
    if not text.strip():
        return []

    token_limit = {
        "HISTORICAL_TICKET": cfg.ticket_chunk_tokens,
        "RCA_DOCUMENT": cfg.rca_chunk_tokens,
        "SOP": cfg.sop_chunk_tokens,
        "FAQ": cfg.faq_chunk_tokens,
        "APP_DOC": cfg.app_doc_chunk_tokens,
    }.get(source_type, cfg.default_chunk_tokens)

    overlap = cfg.default_overlap_tokens
    sentences = _sentence_split(text)

    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0

    for sentence in sentences:
        s_tokens = _estimate_tokens(sentence)
        if current and current_tokens + s_tokens > token_limit:
            chunk = " ".join(current).strip()
            if _estimate_tokens(chunk) >= cfg.min_chunk_tokens:
                chunks.append(chunk)

            # Overlap by taking tail sentences.
            tail: list[str] = []
            tail_tokens = 0
            for sent in reversed(current):
                t = _estimate_tokens(sent)
                if tail_tokens + t > overlap:
                    break
                tail.append(sent)
                tail_tokens += t
            current = list(reversed(tail))
            current_tokens = tail_tokens

        current.append(sentence)
        current_tokens += s_tokens

    if current:
        chunk = " ".join(current).strip()
        if _estimate_tokens(chunk) >= cfg.min_chunk_tokens or not chunks:
            chunks.append(chunk)

    return chunks


# -----------------------------------------------------------------------------
# 4) RETRIEVAL PIPELINE (Semantic + Hybrid + Metadata filter)
# -----------------------------------------------------------------------------


@dataclass
class RetrievalFilters:
    source_types: list[str] | None = None
    module: str | None = None
    issue_category: str | None = None
    severity: str | None = None
    user_type: str | None = None
    proposal_number: str | None = None
    language: str | None = None


@dataclass
class RetrievalRequest:
    request_id: str
    query: str
    semantic_k: int = 30
    lexical_k: int = 30
    fused_k: int = 12
    filters: RetrievalFilters = RetrievalFilters()


@dataclass
class RetrievalHit:
    chunk_id: str
    document_id: str
    source_type: str
    text: str
    semantic_score: float = 0.0
    lexical_score: float = 0.0
    fused_score: float = 0.0
    citation: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None


def _build_filter_sql(filters: RetrievalFilters) -> tuple[str, list[Any]]:
    clauses = ["d.is_active = TRUE"]
    args: list[Any] = []
    idx = 1

    if filters.source_types:
        clauses.append(f"d.source_type = ANY(${idx}::text[])")
        args.append(filters.source_types)
        idx += 1
    if filters.module:
        clauses.append(f"d.module = ${idx}")
        args.append(filters.module)
        idx += 1
    if filters.issue_category:
        clauses.append(f"d.issue_category = ${idx}")
        args.append(filters.issue_category)
        idx += 1
    if filters.severity:
        clauses.append(f"d.severity = ${idx}")
        args.append(filters.severity)
        idx += 1
    if filters.user_type:
        clauses.append(f"d.user_type = ${idx}")
        args.append(filters.user_type)
        idx += 1
    if filters.proposal_number:
        clauses.append(f"d.proposal_number = ${idx}")
        args.append(filters.proposal_number)
        idx += 1
    if filters.language:
        clauses.append(f"d.language = ${idx}")
        args.append(filters.language)
        idx += 1

    return " AND ".join(clauses), args


def reciprocal_rank_fusion(rank_a: list[str], rank_b: list[str], k: int = 60) -> dict[str, float]:
    scores: dict[str, float] = {}
    for idx, cid in enumerate(rank_a, start=1):
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + idx)
    for idx, cid in enumerate(rank_b, start=1):
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + idx)
    return scores


class HybridRetriever:
    def __init__(self, pool: asyncpg.Pool, embedder: Embedder) -> None:
        self.pool = pool
        self.embedder = embedder

    async def retrieve(self, req: RetrievalRequest) -> list[RetrievalHit]:
        query_vector = await self.embedder.embed_query(req.query)
        where_sql, filter_args = _build_filter_sql(req.filters)

        semantic_sql = f"""
        SELECT
            c.id::text AS chunk_id,
            c.document_id::text AS document_id,
            d.source_type,
            c.chunk_text,
            (1 - (c.embedding <=> $1::vector)) AS semantic_score,
            c.citation_label,
            c.source_uri,
            c.page_number,
            c.section_path,
            c.char_start,
            c.char_end,
            c.metadata
        FROM rag_chunks c
        JOIN rag_documents d ON d.id = c.document_id
        WHERE {where_sql}
        ORDER BY c.embedding <=> $1::vector
        LIMIT {req.semantic_k}
        """

        lexical_sql = f"""
        SELECT
            c.id::text AS chunk_id,
            c.document_id::text AS document_id,
            d.source_type,
            c.chunk_text,
            ts_rank_cd(c.chunk_tsv, plainto_tsquery('simple', $1)) AS lexical_score,
            c.citation_label,
            c.source_uri,
            c.page_number,
            c.section_path,
            c.char_start,
            c.char_end,
            c.metadata
        FROM rag_chunks c
        JOIN rag_documents d ON d.id = c.document_id
        WHERE {where_sql} AND c.chunk_tsv @@ plainto_tsquery('simple', $1)
        ORDER BY lexical_score DESC
        LIMIT {req.lexical_k}
        """

        async with self.pool.acquire() as conn:
            semantic_rows = await conn.fetch(semantic_sql, query_vector, *filter_args)
            lexical_rows = await conn.fetch(lexical_sql, req.query, *filter_args)

            semantic_rank = [r["chunk_id"] for r in semantic_rows]
            lexical_rank = [r["chunk_id"] for r in lexical_rows]
            fused = reciprocal_rank_fusion(semantic_rank, lexical_rank)

            merged: dict[str, RetrievalHit] = {}
            for row in semantic_rows:
                cid = row["chunk_id"]
                merged[cid] = RetrievalHit(
                    chunk_id=cid,
                    document_id=row["document_id"],
                    source_type=row["source_type"],
                    text=row["chunk_text"],
                    semantic_score=float(row["semantic_score"] or 0.0),
                    fused_score=fused.get(cid, 0.0),
                    citation={
                        "label": row["citation_label"],
                        "source_uri": row["source_uri"],
                        "page": row["page_number"],
                        "section": row["section_path"],
                        "span": [row["char_start"], row["char_end"]],
                    },
                    metadata=dict(row["metadata"] or {}),
                )

            for row in lexical_rows:
                cid = row["chunk_id"]
                if cid not in merged:
                    merged[cid] = RetrievalHit(
                        chunk_id=cid,
                        document_id=row["document_id"],
                        source_type=row["source_type"],
                        text=row["chunk_text"],
                        lexical_score=float(row["lexical_score"] or 0.0),
                        fused_score=fused.get(cid, 0.0),
                        citation={
                            "label": row["citation_label"],
                            "source_uri": row["source_uri"],
                            "page": row["page_number"],
                            "section": row["section_path"],
                            "span": [row["char_start"], row["char_end"]],
                        },
                        metadata=dict(row["metadata"] or {}),
                    )
                else:
                    merged[cid].lexical_score = float(row["lexical_score"] or 0.0)
                    merged[cid].fused_score = fused.get(cid, merged[cid].fused_score)

            ranked = sorted(merged.values(), key=lambda x: x.fused_score, reverse=True)[: req.fused_k]

            await conn.execute(
                """
                INSERT INTO rag_retrieval_log
                    (request_id, query_text, semantic_k, lexical_k, fused_k, filters, top_chunk_ids, top_scores)
                VALUES
                    ($1::uuid, $2, $3, $4, $5, $6::jsonb, $7::jsonb, $8::jsonb)
                """,
                req.request_id,
                req.query,
                req.semantic_k,
                req.lexical_k,
                req.fused_k,
                {
                    "source_types": req.filters.source_types,
                    "module": req.filters.module,
                    "issue_category": req.filters.issue_category,
                    "severity": req.filters.severity,
                    "user_type": req.filters.user_type,
                    "proposal_number": req.filters.proposal_number,
                    "language": req.filters.language,
                },
                [h.chunk_id for h in ranked],
                [h.fused_score for h in ranked],
            )

            return ranked


# -----------------------------------------------------------------------------
# 5) RE-RANKING PIPELINE
# -----------------------------------------------------------------------------


class Reranker(Protocol):
    async def score_pairs(self, query: str, passages: list[str]) -> list[float]:
        ...


@dataclass
class RerankConfig:
    enabled: bool = True
    top_n: int = 8
    min_score: float = 0.05


async def rerank_hits(
    query: str,
    hits: list[RetrievalHit],
    reranker: Reranker | None,
    cfg: RerankConfig,
) -> list[RetrievalHit]:
    if not cfg.enabled or not reranker or not hits:
        return hits[: cfg.top_n]

    passages = [h.text for h in hits]
    scores = await reranker.score_pairs(query, passages)
    rescored: list[RetrievalHit] = []

    for hit, score in zip(hits, scores):
        # Combine fused retrieval score with rerank score.
        combined = 0.55 * hit.fused_score + 0.45 * max(0.0, float(score))
        hit.fused_score = combined
        rescored.append(hit)

    rescored.sort(key=lambda h: h.fused_score, reverse=True)
    filtered = [h for h in rescored if h.fused_score >= cfg.min_score]
    return filtered[: cfg.top_n]


# -----------------------------------------------------------------------------
# 6) PROMPT TEMPLATES WITH CITATION SUPPORT
# -----------------------------------------------------------------------------


PROMPT_SUPPORT_RCA = """
You are a support incident analyst for PARIVESH.

Task:
1. Infer probable root cause.
2. Provide a concise resolution plan.
3. Cite evidence chunks using [CIT-<n>] markers.

Rules:
- Use only retrieved context for factual claims.
- If evidence is insufficient, explicitly say so.
- Keep response deterministic and structured.

User Query:
{query}

Retrieved Context:
{context}

Return JSON:
{{
  "probable_rca": "...",
  "resolution_steps": ["..."],
  "citations": ["CIT-1", "CIT-2"],
  "known_unknowns": ["..."]
}}
""".strip()


PROMPT_SUPPORT_RESPONSE = """
You are PARIVESH support assistant.

Draft an end-user response based on the approved resolution.
Use a formal and helpful tone.

Rules:
- Include only relevant next steps.
- Include citation references at the end when needed.
- Do not expose internal system details.

Ticket Summary:
{ticket_summary}

Resolution:
{resolution}

Citations:
{citations}
""".strip()


def format_cited_context(hits: list[RetrievalHit]) -> tuple[str, list[dict[str, Any]]]:
    lines: list[str] = []
    citation_index: list[dict[str, Any]] = []

    for i, hit in enumerate(hits, start=1):
        cid = f"CIT-{i}"
        lines.append(
            f"[{cid}] source_type={hit.source_type} chunk_id={hit.chunk_id} text={hit.text}"
        )
        citation_index.append(
            {
                "citation_id": cid,
                "chunk_id": hit.chunk_id,
                "document_id": hit.document_id,
                "source_type": hit.source_type,
                "source": hit.citation,
            }
        )

    return "\n".join(lines), citation_index


# -----------------------------------------------------------------------------
# 7) CONFIDENCE CALCULATION LOGIC
# -----------------------------------------------------------------------------


@dataclass
class ConfidenceBreakdown:
    retrieval_quality: float
    rerank_quality: float
    citation_coverage: float
    source_diversity: float
    metadata_match: float
    final_confidence: float


def calculate_confidence(
    hits: list[RetrievalHit],
    used_citation_ids: list[str],
    expected_filters: RetrievalFilters,
) -> ConfidenceBreakdown:
    if not hits:
        return ConfidenceBreakdown(0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    top_scores = [max(0.0, h.fused_score) for h in hits[:5]]
    retrieval_quality = min(1.0, sum(top_scores) / max(1, len(top_scores)) * 4.0)

    spread = 0.0
    if len(top_scores) > 1:
        mean = sum(top_scores) / len(top_scores)
        variance = sum((s - mean) ** 2 for s in top_scores) / len(top_scores)
        spread = math.sqrt(variance)
    rerank_quality = max(0.0, min(1.0, retrieval_quality - min(spread, 0.4)))

    citation_coverage = min(1.0, len(set(used_citation_ids)) / max(1, min(4, len(hits))))

    diversity = len({h.source_type for h in hits[:6]})
    source_diversity = min(1.0, diversity / 4.0)

    metadata_matches = 0
    checks = 0
    for hit in hits[:6]:
        if expected_filters.module:
            checks += 1
            if str(hit.metadata.get("module", "")) == expected_filters.module:
                metadata_matches += 1
        if expected_filters.issue_category:
            checks += 1
            if str(hit.metadata.get("issue_category", "")) == expected_filters.issue_category:
                metadata_matches += 1
    metadata_match = 0.8 if checks == 0 else (metadata_matches / checks)

    final_confidence = max(
        0.0,
        min(
            1.0,
            (
                0.35 * retrieval_quality
                + 0.25 * rerank_quality
                + 0.20 * citation_coverage
                + 0.10 * source_diversity
                + 0.10 * metadata_match
            ),
        ),
    )

    return ConfidenceBreakdown(
        retrieval_quality=retrieval_quality,
        rerank_quality=rerank_quality,
        citation_coverage=citation_coverage,
        source_diversity=source_diversity,
        metadata_match=metadata_match,
        final_confidence=final_confidence,
    )


# -----------------------------------------------------------------------------
# 8) SAMPLE CODE (END-TO-END QUERY PIPELINE)
# -----------------------------------------------------------------------------


@dataclass
class RAGAnswer:
    answer_json: dict[str, Any]
    citations: list[dict[str, Any]]
    confidence: ConfidenceBreakdown


class LLMClient(Protocol):
    async def ask_json(self, prompt: str) -> dict[str, Any]:
        ...


class TicketRAGEngine:
    def __init__(
        self,
        retriever: HybridRetriever,
        llm: LLMClient,
        reranker: Reranker | None = None,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.reranker = reranker
        self.rerank_cfg = RerankConfig()

    async def answer(
        self,
        *,
        request_id: str,
        query: str,
        filters: RetrievalFilters,
    ) -> RAGAnswer:
        # Step 1: Hybrid retrieve
        hits = await self.retriever.retrieve(
            RetrievalRequest(
                request_id=request_id,
                query=query,
                semantic_k=40,
                lexical_k=40,
                fused_k=14,
                filters=filters,
            )
        )

        # Step 2: Re-rank
        reranked = await rerank_hits(query, hits, self.reranker, self.rerank_cfg)

        # Step 3: Prompt with citation map
        context_text, citation_index = format_cited_context(reranked)
        prompt = PROMPT_SUPPORT_RCA.format(query=query, context=context_text)
        answer_json = await self.llm.ask_json(prompt)

        # Step 4: Confidence scoring
        used_citations = [str(c) for c in answer_json.get("citations", [])]
        conf = calculate_confidence(reranked, used_citations, filters)

        return RAGAnswer(answer_json=answer_json, citations=citation_index, confidence=conf)


# -----------------------------------------------------------------------------
# Optional helpers for ingestion path
# -----------------------------------------------------------------------------


async def ingest_document(
    conn: asyncpg.Connection,
    *,
    source_type: str,
    source_id: str,
    title: str,
    body: str,
    metadata: dict[str, Any],
    embedder: Embedder,
    embedding_cfg: EmbeddingConfig,
    chunk_cfg: ChunkingConfig,
) -> str:
    doc_row = await conn.fetchrow(
        """
        INSERT INTO rag_documents (source_type, source_id, title, body, module, issue_category, severity,
                                   proposal_number, user_type, language, metadata)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb)
        ON CONFLICT (source_type, source_id)
        DO UPDATE SET
            title = EXCLUDED.title,
            body = EXCLUDED.body,
            metadata = EXCLUDED.metadata,
            updated_at = NOW()
        RETURNING id::text
        """,
        source_type,
        source_id,
        title,
        body,
        metadata.get("module"),
        metadata.get("issue_category"),
        metadata.get("severity"),
        metadata.get("proposal_number"),
        metadata.get("user_type"),
        metadata.get("language", "en"),
        metadata,
    )
    document_id = str(doc_row["id"])

    chunks = chunk_text(source_type, body, chunk_cfg)
    vectors = await embedder.embed_texts(chunks)

    await conn.execute("DELETE FROM rag_chunks WHERE document_id = $1::uuid", document_id)
    for idx, (chunk, vector) in enumerate(zip(chunks, vectors), start=1):
        await conn.execute(
            """
            INSERT INTO rag_chunks (
                document_id, chunk_index, chunk_text, token_count,
                embedding_model, embedding_dim, embedding,
                citation_label, source_uri, page_number, section_path,
                char_start, char_end, metadata
            )
            VALUES (
                $1::uuid, $2, $3, $4,
                $5, $6, $7::vector,
                $8, $9, $10, $11,
                $12, $13, $14::jsonb
            )
            """,
            document_id,
            idx,
            chunk,
            _estimate_tokens(chunk),
            embedding_cfg.model_name,
            embedding_cfg.dimensions,
            vector,
            f"{source_type}-{source_id}-{idx}",
            metadata.get("source_uri"),
            metadata.get("page_number"),
            metadata.get("section_path"),
            metadata.get("char_start"),
            metadata.get("char_end"),
            metadata,
        )

    return document_id
