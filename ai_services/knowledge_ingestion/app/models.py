from __future__ import annotations

from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    source_file: str = Field(default="/app/data/historical_tickets.json")
    language: str = Field(default="en", min_length=2, max_length=5)
    force_reembed: bool = False


class IngestResponse(BaseModel):
    source_file: str
    processed: int
    inserted: int
    updated: int
    skipped: int


class HistoricalTicketRecord(BaseModel):
    ticket_ref: str
    ticket_text: str
    classification: str
    module: str | None = None
    issue_category: str | None = None
    severity: str | None = None
    rca: str
    resolution: str
