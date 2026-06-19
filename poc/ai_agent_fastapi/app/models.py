from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ResolveRequest(BaseModel):
    ticket_text: str = Field(min_length=10, max_length=5000)
    model_name: str | None = Field(default=None, min_length=1, max_length=120)


class SimilarIssue(BaseModel):
    ticket_ref: str
    ticket_text: str
    classification: str
    module: str | None = None
    issue_category: str | None = None
    severity: str | None = None
    rca: str
    resolution: str
    hybrid_score: float


class ResolveResponse(BaseModel):
    ticket_classification: dict[str, Any]
    similar_historical_issues: list[SimilarIssue]
    rca: str
    suggested_resolution: str
    confidence_score: float
