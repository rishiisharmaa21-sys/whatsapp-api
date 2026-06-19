from __future__ import annotations

import re
from difflib import SequenceMatcher


STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "into",
    "after",
    "while",
    "under",
    "over",
    "user",
    "issue",
    "service",
    "portal",
    "proposal",
    "ticket",
    "reports",
    "report",
    "during",
    "though",
}


def normalize_text(text: str) -> str:
    compact = re.sub(r"[^a-z0-9\s\-/]", " ", text.lower())
    return re.sub(r"\s+", " ", compact).strip()


def contains_phrase(text: str, phrase: str) -> bool:
    return normalize_text(phrase) in normalize_text(text)


def extract_keywords(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9][a-z0-9\-/]{2,}", normalize_text(text))
    return {token for token in tokens if token not in STOPWORDS}


def similarity_score(left: str, right: str) -> float:
    if not left.strip() or not right.strip():
        return 0.0
    return SequenceMatcher(None, normalize_text(left), normalize_text(right)).ratio()


def fact_coverage(text: str, required_facts: list[str]) -> float:
    if not required_facts:
        return 1.0
    matched = sum(1 for fact in required_facts if contains_phrase(text, fact))
    return matched / len(required_facts)


def precision_at_k(predicted_refs: list[str], relevant_refs: list[str], k: int = 5) -> tuple[int, float]:
    top_k = predicted_refs[:k]
    hits = sum(1 for ref in top_k if ref in set(relevant_refs))
    return hits, hits / k


def text_accuracy(similarity: float, coverage: float, similarity_threshold: float = 0.72, coverage_threshold: float = 0.6) -> bool:
    return similarity >= similarity_threshold or coverage >= coverage_threshold


def hallucination_score(predicted_texts: list[str], evidence_texts: list[str], allowed_terms: list[str]) -> tuple[bool, float]:
    combined_prediction = " ".join(text for text in predicted_texts if text)
    predicted_tokens = extract_keywords(combined_prediction)
    if not predicted_tokens:
        return False, 0.0

    support_tokens: set[str] = set()
    for text in evidence_texts:
        support_tokens |= extract_keywords(text)
    for term in allowed_terms:
        support_tokens |= extract_keywords(term)

    unsupported = predicted_tokens - support_tokens
    unsupported_ratio = len(unsupported) / max(1, len(predicted_tokens))
    return unsupported_ratio > 0.45, unsupported_ratio


def aggregate_confidence(scores: list[float]) -> float:
    if not scores:
        return 0.0
    ordered = sorted(scores, reverse=True)
    top1 = ordered[0]
    top2 = ordered[1] if len(ordered) > 1 else 0.0
    top3_avg = sum(ordered[:3]) / min(3, len(ordered))
    confidence = 0.5 * top1 + 0.3 * top3_avg + 0.2 * max(0.0, top1 - top2)
    return max(0.0, min(1.0, confidence))