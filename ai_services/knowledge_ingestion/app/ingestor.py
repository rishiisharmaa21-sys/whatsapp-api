from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import asyncpg
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from .db import to_pgvector_literal
from .models import HistoricalTicketRecord


def _compute_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _compose_document_content(record: HistoricalTicketRecord) -> str:
    return (
        f"Ticket Ref: {record.ticket_ref}\n"
        f"Ticket Text: {record.ticket_text}\n"
        f"Category: {record.classification}\n"
        f"Module: {record.module or 'UNKNOWN'}\n"
        f"Issue Category: {record.issue_category or 'UNKNOWN'}\n"
        f"Severity: {record.severity or 'UNKNOWN'}\n"
        f"RCA: {record.rca}\n"
        f"Resolution: {record.resolution}"
    )


def _build_metadata(record: HistoricalTicketRecord, language: str) -> dict[str, Any]:
    return {
        "ticket_ref": record.ticket_ref,
        "category": record.classification,
        "module": record.module,
        "issue_category": record.issue_category,
        "severity": record.severity,
        "rca": record.rca,
        "resolution": record.resolution,
        "language": language,
    }


def _load_records(source_file: str) -> list[HistoricalTicketRecord]:
    raw = json.loads(Path(source_file).read_text(encoding="utf-8"))
    return [HistoricalTicketRecord(**item) for item in raw]


async def ingest_historical_tickets(
    *,
    conn: asyncpg.Connection,
    embedder: GoogleGenerativeAIEmbeddings,
    source_file: str,
    language: str,
    force_reembed: bool,
) -> dict[str, int]:
    records = _load_records(source_file)

    processed = 0
    inserted = 0
    updated = 0
    skipped = 0

    for record in records:
        processed += 1

        content = _compose_document_content(record)
        content_hash = _compute_hash(content)
        metadata = _build_metadata(record, language)

        existing = await conn.fetchrow(
            """
            SELECT id, content_hash
            FROM knowledge_documents
            WHERE doc_type = 'TICKET' AND source_ref = $1
            """,
            record.ticket_ref,
        )

        if existing and existing["content_hash"] == content_hash and not force_reembed:
            skipped += 1
            continue

        vector = embedder.embed_query(content)
        vector_literal = to_pgvector_literal(vector)

        if existing:
            document_id = str(existing["id"])
            await conn.execute(
                """
                UPDATE knowledge_documents
                SET title = $2,
                    content = $3,
                    content_hash = $4,
                    category = $5,
                    sub_category = $6,
                    language = $7,
                    metadata = $8::jsonb,
                    updated_at = NOW()
                WHERE id = $1::uuid
                """,
                document_id,
                record.ticket_ref,
                content,
                content_hash,
                record.classification,
                record.issue_category,
                language,
                metadata,
            )
            await conn.execute("DELETE FROM document_chunks WHERE document_id = $1::uuid", document_id)
            updated += 1
        else:
            row = await conn.fetchrow(
                """
                INSERT INTO knowledge_documents (
                    doc_type, title, source_ref, content, content_hash,
                    category, sub_category, language, metadata
                )
                VALUES (
                    'TICKET', $1, $2, $3, $4,
                    $5, $6, $7, $8::jsonb
                )
                RETURNING id::text
                """,
                record.ticket_ref,
                record.ticket_ref,
                content,
                content_hash,
                record.classification,
                record.issue_category,
                language,
                metadata,
            )
            document_id = str(row["id"])
            inserted += 1

        await conn.execute(
            """
            INSERT INTO document_chunks (
                document_id, chunk_index, chunk_text, embedding, token_count
            )
            VALUES (
                $1::uuid, 1, $2, $3::vector, $4
            )
            ON CONFLICT (document_id, chunk_index)
            DO UPDATE SET chunk_text = EXCLUDED.chunk_text,
                          embedding = EXCLUDED.embedding,
                          token_count = EXCLUDED.token_count
            """,
            document_id,
            content,
            vector_literal,
            max(1, len(content) // 4),
        )

    return {
        "processed": processed,
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
    }
