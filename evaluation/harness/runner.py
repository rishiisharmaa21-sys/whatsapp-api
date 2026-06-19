from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx

from .metrics import (
    aggregate_confidence,
    fact_coverage,
    hallucination_score,
    precision_at_k,
    similarity_score,
    text_accuracy,
)
from .schemas import (
    AgentPrediction,
    BenchmarkResult,
    BenchmarkSummary,
    CaseEvaluation,
    EvaluationCase,
    GroundTruthCase,
)


def _read_jsonl(path: Path, model_type):
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        records.append(model_type.model_validate_json(stripped))
    return records


class EvaluationHarness:
    def __init__(self, base_url: str, endpoint: str = "/poc/resolve", timeout: float = 60.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.endpoint = endpoint
        self.timeout = timeout

    def load_dataset(self, dataset_path: Path, ground_truth_path: Path) -> tuple[list[EvaluationCase], dict[str, GroundTruthCase]]:
        cases = _read_jsonl(dataset_path, EvaluationCase)
        truths = _read_jsonl(ground_truth_path, GroundTruthCase)
        return cases, {truth.case_id: truth for truth in truths}

    def invoke_agent(self, ticket_text: str) -> AgentPrediction:
        url = f"{self.base_url}{self.endpoint}"
        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(url, json={"ticket_text": ticket_text})
            response.raise_for_status()
        return AgentPrediction.model_validate(response.json())

    def evaluate_case(self, case: EvaluationCase, truth: GroundTruthCase) -> CaseEvaluation:
        prediction = self.invoke_agent(case.ticket_text)
        predicted_classification = str(prediction.ticket_classification.get("classification", "")).upper() or None
        expected_classification = truth.classification.classification.upper()

        predicted_refs = [item.ticket_ref for item in prediction.similar_historical_issues]
        hits, p_at_5 = precision_at_k(predicted_refs, truth.retrieval.relevant_refs, k=5)

        rca_similarity = similarity_score(prediction.rca, truth.rca.reference)
        rca_coverage = fact_coverage(prediction.rca, truth.rca.required_facts)
        resolution_similarity = similarity_score(prediction.suggested_resolution, truth.resolution.reference)
        resolution_coverage = fact_coverage(prediction.suggested_resolution, truth.resolution.required_facts)

        evidence_texts = [case.ticket_text, truth.rca.reference, truth.resolution.reference]
        evidence_citations = []
        retrieval_scores = []
        for item in prediction.similar_historical_issues[:5]:
            evidence_texts.extend([item.ticket_text, item.rca, item.resolution])
            retrieval_scores.append(float(item.hybrid_score or 0.0))
            evidence_citations.append(
                {
                    "ticket_ref": item.ticket_ref,
                    "hybrid_score": float(item.hybrid_score or 0.0),
                    "excerpt": item.ticket_text[:180],
                }
            )

        hallucinated, unsupported_ratio = hallucination_score(
            [prediction.rca, prediction.suggested_resolution],
            evidence_texts,
            truth.hallucination.allowed_terms,
        )

        return CaseEvaluation(
            case_id=case.case_id,
            ticket_ref=case.ticket_ref,
            predicted_classification=predicted_classification,
            expected_classification=expected_classification,
            classification_correct=predicted_classification == expected_classification,
            retrieval_hits=hits,
            retrieval_precision_at_5=round(p_at_5, 4),
            predicted_refs=predicted_refs,
            relevant_refs=truth.retrieval.relevant_refs,
            rca_similarity=round(rca_similarity, 4),
            rca_fact_coverage=round(rca_coverage, 4),
            rca_correct=text_accuracy(rca_similarity, rca_coverage),
            resolution_similarity=round(resolution_similarity, 4),
            resolution_fact_coverage=round(resolution_coverage, 4),
            resolution_correct=text_accuracy(resolution_similarity, resolution_coverage),
            hallucination_detected=hallucinated,
            hallucination_unsupported_ratio=round(unsupported_ratio, 4),
            response_confidence=round(
                aggregate_confidence(retrieval_scores) if retrieval_scores else float(prediction.confidence_score or 0.0),
                4,
            ),
            evidence_citations=evidence_citations,
            raw_response=prediction.model_dump(mode="json"),
        )

    def run(self, dataset_path: Path, ground_truth_path: Path) -> BenchmarkResult:
        cases, truths = self.load_dataset(dataset_path, ground_truth_path)
        evaluations: list[CaseEvaluation] = []
        for case in cases:
            truth = truths.get(case.case_id)
            if truth is None:
                raise ValueError(f"Missing ground truth for case_id={case.case_id}")
            evaluations.append(self.evaluate_case(case, truth))

        total = len(evaluations)
        summary = BenchmarkSummary(
            total_cases=total,
            classification_accuracy=round(sum(1 for item in evaluations if item.classification_correct) / total, 4),
            retrieval_precision_at_5=round(sum(item.retrieval_precision_at_5 for item in evaluations) / total, 4),
            rca_accuracy=round(sum(1 for item in evaluations if item.rca_correct) / total, 4),
            resolution_accuracy=round(sum(1 for item in evaluations if item.resolution_correct) / total, 4),
            hallucination_rate=round(sum(1 for item in evaluations if item.hallucination_detected) / total, 4),
            average_response_confidence=round(sum(item.response_confidence for item in evaluations) / total, 4),
        )
        return BenchmarkResult(
            generated_at=datetime.now(UTC).isoformat(),
            base_url=self.base_url,
            endpoint=self.endpoint,
            summary=summary,
            cases=evaluations,
        )


def run_benchmark(base_url: str, endpoint: str, dataset_path: Path, ground_truth_path: Path, output_path: Path) -> BenchmarkResult:
    harness = EvaluationHarness(base_url=base_url, endpoint=endpoint)
    result = harness.run(dataset_path=dataset_path, ground_truth_path=ground_truth_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result.model_dump(mode="json"), indent=2), encoding="utf-8")
    return result