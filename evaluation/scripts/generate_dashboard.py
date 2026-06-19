from __future__ import annotations

import argparse
import json
from pathlib import Path


def render_metric_card(label: str, value: float, threshold: float | None = None) -> str:
    status = "neutral"
    if threshold is not None:
        status = "good" if value >= threshold else "bad"
    return (
        f'<div class="metric-card {status}">'
        f'<div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value:.2%}</div>'
        "</div>"
    )


def build_case_rows(cases: list[dict]) -> str:
    rows = []
    for case in cases:
        rows.append(
            "<tr>"
            f"<td>{case['case_id']}</td>"
            f"<td>{case.get('ticket_ref') or ''}</td>"
            f"<td>{case.get('predicted_classification') or ''}</td>"
            f"<td>{case['expected_classification']}</td>"
            f"<td>{'PASS' if case['classification_correct'] else 'FAIL'}</td>"
            f"<td>{case['retrieval_precision_at_5']:.2%}</td>"
            f"<td>{'PASS' if case['rca_correct'] else 'FAIL'}</td>"
            f"<td>{'PASS' if case['resolution_correct'] else 'FAIL'}</td>"
            f"<td>{'YES' if case['hallucination_detected'] else 'NO'}</td>"
            f"<td>{case['response_confidence']:.2%}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate HTML dashboard from benchmark output.")
    parser.add_argument("--input", default="evaluation/results/full_benchmark.json")
    parser.add_argument("--template", default="evaluation/dashboard/template.html")
    parser.add_argument("--output", default="evaluation/dashboard/report.html")
    args = parser.parse_args()

    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    summary = payload["summary"]
    template = Path(args.template).read_text(encoding="utf-8")

    metric_cards = "\n".join(
        [
            render_metric_card("Classification Accuracy", summary["classification_accuracy"], 0.85),
            render_metric_card("Retrieval Precision@5", summary["retrieval_precision_at_5"], 0.80),
            render_metric_card("RCA Accuracy", summary["rca_accuracy"], 0.85),
            render_metric_card("Resolution Accuracy", summary["resolution_accuracy"], 0.90),
            render_metric_card("Hallucination Rate", 1 - summary["hallucination_rate"], 0.95),
            render_metric_card("Avg Response Confidence", summary["average_response_confidence"], 0.75),
        ]
    )

    html = (
        template.replace("__GENERATED_AT__", payload["generated_at"])
        .replace("__BASE_URL__", payload["base_url"])
        .replace("__TOTAL_CASES__", str(summary["total_cases"]))
        .replace("__METRIC_CARDS__", metric_cards)
        .replace("__CASE_ROWS__", build_case_rows(payload["cases"]))
        .replace("__RAW_JSON__", json.dumps(payload, indent=2))
    )
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    print(f"Dashboard written to {output_path}")


if __name__ == "__main__":
    main()