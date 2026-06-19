from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from google.generativeai import configure
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from .db import create_pool
from .ingestor import ingest_historical_tickets
from .models import IngestRequest, IngestResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if api_key:
        configure(api_key=api_key)

    app.state.db_pool = await create_pool()
    app.state.embedding_model_name = os.getenv("EMBEDDING_MODEL", "models/text-embedding-004")
    app.state.google_api_key = api_key
    yield
    await app.state.db_pool.close()


app = FastAPI(title="PARIVESH Knowledge Ingestion Service", version="1.0.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ingest", response_model=IngestResponse)
async def ingest(request: IngestRequest) -> IngestResponse:
    if not app.state.google_api_key:
        raise HTTPException(status_code=400, detail="GOOGLE_API_KEY is required for embedding generation")

    embedder = GoogleGenerativeAIEmbeddings(
        model=app.state.embedding_model_name,
        google_api_key=app.state.google_api_key,
    )

    async with app.state.db_pool.acquire() as conn:
        async with conn.transaction():
            result = await ingest_historical_tickets(
                conn=conn,
                embedder=embedder,
                source_file=request.source_file,
                language=request.language,
                force_reembed=request.force_reembed,
            )

    return IngestResponse(source_file=request.source_file, **result)
