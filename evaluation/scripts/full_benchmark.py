from __future__ import annotations

import argparse
from pathlib import Path

from evaluation.harness.runner import run_benchmark


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the full PARIVESH support agent benchmark.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--endpoint", default="/poc/resolve")
    parser.add_argument("--dataset", default="evaluation/data/evaluation_dataset.jsonl")
    parser.add_argument("--ground-truth", default="evaluation/data/ground_truth.jsonl")
    parser.add_argument("--output", default="evaluation/results/full_benchmark.json")
    args = parser.parse_args()

    result = run_benchmark(
        base_url=args.base_url,
        endpoint=args.endpoint,
        dataset_path=Path(args.dataset),
        ground_truth_path=Path(args.ground_truth),
        output_path=Path(args.output),
    )
    print(result.summary.model_dump_json(indent=2))


if __name__ == "__main__":
    main()