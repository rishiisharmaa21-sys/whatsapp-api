from __future__ import annotations

import logging
from collections import deque
from logging.handlers import RotatingFileHandler
import os
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException
from google.generativeai import configure

from .db import create_pool, to_pgvector_literal
from .models import ResolveRequest, ResolveResponse
from .workflow import WorkflowEngine
from .routes import communications


LOG_FILE = Path(os.getenv("PARIVESH_FASTAPI_LOG_FILE", "/var/log/parivesh/fastapi-agent.log"))


def configure_logging() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO))

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s - %(message)s")
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.setLevel(root.level)

    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(root.level)

    root.addHandler(console)
    root.addHandler(file_handler)
    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(logger_name)
        logger.handlers.clear()
        logger.propagate = True


configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.getenv("GOOGLE_API_KEY"):
        configure(api_key=os.getenv("GOOGLE_API_KEY"))

    pool = await create_pool()
    app.state.db_pool = pool
    data_path = Path(__file__).resolve().parents[2] / "data" / "historical_tickets.json"
    app.state.engine = WorkflowEngine(pool, data_path)
    app.state.graph = app.state.engine.build()
    yield
    if pool is not None:
        await pool.close()


app = FastAPI(title="PARIVESH POC AI Agent", version="1.0.0", lifespan=lifespan)

# Include routers
app.include_router(communications.router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/logs")
async def logs(tail: int = 120) -> dict[str, Any]:
    line_count = max(10, min(tail, 500))
    if not LOG_FILE.exists():
        return {
            "service": "fastapi",
            "log_file": str(LOG_FILE),
            "tail": line_count,
            "available": False,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "lines": [],
        }

    buffer: deque[str] = deque(maxlen=line_count)
    with LOG_FILE.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            buffer.append(line.rstrip("\n"))

    return {
        "service": "fastapi",
        "log_file": str(LOG_FILE),
        "tail": line_count,
        "available": True,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "lines": list(buffer),
    }


@app.post("/poc/seed-embeddings")
async def seed_embeddings() -> dict:
    engine: WorkflowEngine = app.state.engine
    embedder = engine._build_embedder()
    if embedder is None:
        raise HTTPException(status_code=400, detail="GOOGLE_API_KEY required for embedding seeding")
    if app.state.db_pool is None:
        raise HTTPException(status_code=400, detail="DATABASE_URL required for embedding seeding")

    async with app.state.db_pool.acquire() as conn:
        rows = await conn.fetch("SELECT id, ticket_text FROM historical_tickets")
        updated = 0
        for row in rows:
            vector = embedder.embed_query(row["ticket_text"])
            literal = to_pgvector_literal(vector)
            await conn.execute(
                """
                INSERT INTO historical_ticket_embeddings(ticket_id, embedding, embedding_model)
                VALUES ($1::uuid, $2::vector, $3)
                ON CONFLICT (ticket_id)
                DO UPDATE SET embedding = EXCLUDED.embedding,
                              embedding_model = EXCLUDED.embedding_model,
                              updated_at = NOW()
                """,
                str(row["id"]),
                literal,
                engine.embedding_model,
            )
            updated += 1

    return {"seeded_embeddings": updated}


@app.post("/poc/resolve", response_model=ResolveResponse)
async def resolve_ticket(request: ResolveRequest) -> ResolveResponse:
    engine: WorkflowEngine = app.state.engine.with_chat_model(request.model_name)
    graph = engine.build()
    state = {
        "ticket_text": request.ticket_text,
        "ticket_classification": {},
        "similar_historical_issues": [],
        "rca": "",
        "suggested_resolution": "",
        "confidence_score": 0.0,
    }
    try:
        result = await graph.ainvoke(state)
    except RuntimeError as ex:
        raise HTTPException(status_code=503, detail=str(ex)) from ex
    return ResolveResponse(**result)
