from __future__ import annotations

import argparse
from pathlib import Path

from evaluation.harness.runner import run_benchmark


def main() -> None:
    parser = argparse.ArgumentParser(description="Run retrieval Precision@5 benchmark.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--endpoint", default="/poc/resolve")
    parser.add_argument("--dataset", default="evaluation/data/evaluation_dataset.jsonl")
    parser.add_argument("--ground-truth", default="evaluation/data/ground_truth.jsonl")
    parser.add_argument("--output", default="evaluation/results/retrieval_eval.json")
    args = parser.parse_args()

    result = run_benchmark(args.base_url, args.endpoint, Path(args.dataset), Path(args.ground_truth), Path(args.output))
    print({
        "total_cases": result.summary.total_cases,
        "retrieval_precision_at_5": result.summary.retrieval_precision_at_5,
    })


if __name__ == "__main__":
    main()