from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class EvaluationCase(BaseModel):
    case_id: str
    ticket_ref: str | None = None
    ticket_text: str = Field(min_length=10)
    language: str = Field(default="en")
    metadata_filters: dict[str, Any] = Field(default_factory=dict)


class ClassificationTruth(BaseModel):
    classification: str
    module: str | None = None
    issue_category: str | None = None
    severity: str | None = None


class RetrievalTruth(BaseModel):
    relevant_refs: list[str] = Field(default_factory=list)


class TextTruth(BaseModel):
    reference: str
    required_facts: list[str] = Field(default_factory=list)


class HallucinationTruth(BaseModel):
    allowed_terms: list[str] = Field(default_factory=list)


class GroundTruthCase(BaseModel):
    case_id: str
    classification: ClassificationTruth
    retrieval: RetrievalTruth
    rca: TextTruth
    resolution: TextTruth
    hallucination: HallucinationTruth = Field(default_factory=HallucinationTruth)


class SimilarIssuePrediction(BaseModel):
    ticket_ref: str
    ticket_text: str
    classification: str
    module: str | None = None
    issue_category: str | None = None
    severity: str | None = None
    rca: str
    resolution: str
    hybrid_score: float = 0.0


class AgentPrediction(BaseModel):
    ticket_classification: dict[str, Any]
    similar_historical_issues: list[SimilarIssuePrediction]
    rca: str
    suggested_resolution: str
    confidence_score: float = 0.0


class CaseEvaluation(BaseModel):
    case_id: str
    ticket_ref: str | None = None
    predicted_classification: str | None = None
    expected_classification: str
    classification_correct: bool
    retrieval_hits: int
    retrieval_precision_at_5: float
    predicted_refs: list[str]
    relevant_refs: list[str]
    rca_similarity: float
    rca_fact_coverage: float
    rca_correct: bool
    resolution_similarity: float
    resolution_fact_coverage: float
    resolution_correct: bool
    hallucination_detected: bool
    hallucination_unsupported_ratio: float
    response_confidence: float
    evidence_citations: list[dict[str, Any]] = Field(default_factory=list)
    raw_response: dict[str, Any] = Field(default_factory=dict)


class BenchmarkSummary(BaseModel):
    total_cases: int
    classification_accuracy: float
    retrieval_precision_at_5: float
    rca_accuracy: float
    resolution_accuracy: float
    hallucination_rate: float
    average_response_confidence: float


class BenchmarkResult(BaseModel):
    generated_at: str
    base_url: str
    endpoint: str
    summary: BenchmarkSummary
    cases: list[CaseEvaluation]