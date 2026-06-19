from __future__ import annotations

import os

import asyncpg


async def create_pool() -> asyncpg.Pool | None:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        return None
    try:
        return await asyncpg.create_pool(
            dsn=database_url,
            min_size=1,
            max_size=5,
            command_timeout=15,
        )
    except Exception:
        return None


def to_pgvector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{x:.8f}" for x in vector) + "]"
