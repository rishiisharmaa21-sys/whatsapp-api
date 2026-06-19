from __future__ import annotations

import argparse
from pathlib import Path

from evaluation.harness.runner import run_benchmark


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RCA, resolution, and hallucination benchmarks.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--endpoint", default="/poc/resolve")
    parser.add_argument("--dataset", default="evaluation/data/evaluation_dataset.jsonl")
    parser.add_argument("--ground-truth", default="evaluation/data/ground_truth.jsonl")
    parser.add_argument("--output", default="evaluation/results/rca_resolution_eval.json")
    args = parser.parse_args()

    result = run_benchmark(args.base_url, args.endpoint, Path(args.dataset), Path(args.ground_truth), Path(args.output))
    print({
        "total_cases": result.summary.total_cases,
        "rca_accuracy": result.summary.rca_accuracy,
        "resolution_accuracy": result.summary.resolution_accuracy,
        "hallucination_rate": result.summary.hallucination_rate,
    })


if __name__ == "__main__":
    main()