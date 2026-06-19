# PARIVESH Support Agent Evaluation Framework

This package evaluates the PARIVESH support agent without modifying agent logic.
It treats the running agent as a black-box system under test and compares
responses from `POST /poc/resolve` against historical ticket ground truth.

## Metrics

- `classification_accuracy`: exact match on top-level classification label.
- `retrieval_precision_at_5`: relevant retrieved ticket refs divided by 5.
- `rca_accuracy`: RCA answer judged correct using reference similarity and
  required fact coverage.
- `resolution_accuracy`: resolution answer judged correct using reference
  similarity and required fact coverage.
- `hallucination_rate`: percentage of cases where RCA or resolution includes a
  high ratio of unsupported content relative to ticket text, retrieved evidence,
  and allowed facts.

## Folder Layout

```text
evaluation/
├── data/
│   ├── evaluation_dataset.jsonl
│   └── ground_truth.jsonl
├── dashboard/
│   └── template.html
├── harness/
│   ├── __init__.py
│   ├── metrics.py
│   ├── runner.py
│   └── schemas.py
├── results/
├── scripts/
│   ├── classification_eval.py
│   ├── full_benchmark.py
│   ├── generate_dashboard.py
│   ├── rca_resolution_eval.py
│   ├── retrieval_eval.py
│   └── run_all.ps1
└── requirements.txt
```

## Evaluation Dataset Format

Each line in `data/evaluation_dataset.jsonl` is a single evaluation case:

```json
{
  "case_id": "eval-0001",
  "ticket_ref": "TKT-POC-0001",
  "ticket_text": "Unable to submit Form-1 for proposal EC/2026/12345, seeing ERR-5042 during upload.",
  "language": "en",
  "metadata_filters": {
    "category": "TECHNICAL",
    "module": "EC",
    "issue_category": "FORM_SUBMISSION"
  }
}
```

## Ground Truth Format

Each line in `data/ground_truth.jsonl` contains the expected result for the
matching `case_id`:

```json
{
  "case_id": "eval-0001",
  "classification": {
    "classification": "TECHNICAL",
    "module": "EC",
    "issue_category": "FORM_SUBMISSION",
    "severity": "HIGH"
  },
  "retrieval": {
    "relevant_refs": ["TKT-POC-0001", "TKT-POC-0005"]
  },
  "rca": {
    "reference": "File validation service timed out while processing large attachment.",
    "required_facts": [
      "file validation service timed out",
      "large attachment"
    ]
  },
  "resolution": {
    "reference": "Retry with file size under 10 MB and validated PDF format; service timeout issue resolved by restart.",
    "required_facts": [
      "file size under 10 mb",
      "validated pdf format",
      "restart"
    ]
  },
  "hallucination": {
    "allowed_terms": [
      "err-5042",
      "ec",
      "upload",
      "pdf",
      "10 mb",
      "restart"
    ]
  }
}
```

## Usage

Install dependencies:

```powershell
pip install -r evaluation/requirements.txt
```

Run the full benchmark against a running local agent:

```powershell
python evaluation/scripts/full_benchmark.py --base-url http://localhost:8000
python evaluation/scripts/generate_dashboard.py --input evaluation/results/full_benchmark.json
```

Or run all benchmark scripts:

```powershell
powershell -ExecutionPolicy Bypass -File evaluation/scripts/run_all.ps1 -BaseUrl http://localhost:8000
```

## Notes

- This framework does not require changes to the agent implementation.
- Hallucination detection is heuristic and intentionally conservative.
- The dataset is seeded from the current historical POC tickets and can be
  expanded to a larger benchmark set later.# PARIVESH Support Agent Evaluation Framework

This package evaluates the PARIVESH support agent as a black-box system.
It does not modify or import agent logic directly. Instead, it calls the
running agent API and scores the responses against historical ticket ground truth.

## What It Measures

- Classification Accuracy
- Retrieval Precision@5
- RCA Accuracy
- Resolution Accuracy
- Hallucination Rate

## Evaluation Model

The framework uses historical tickets in two roles:

1. Query cases in the evaluation dataset
2. Ground-truth references for expected classification, RCA, resolution, and retrieval matches

To avoid inflated retrieval scores from exact self-matches, evaluation queries should
use paraphrased or redacted ticket text where possible.

## Directory Layout

```text
evaluation/
├── README.md
├── requirements.txt
├── run_benchmarks.py
├── generate_dashboard.py
├── data/
│   ├── eval_dataset.sample.json
│   └── ground_truth.sample.json
├── outputs/
│   └── .gitkeep
└── framework/
    ├── __init__.py
    ├── agent_client.py
    ├── dashboard.py
    ├── harness.py
    ├── metrics.py
    └── models.py
```

## Dataset Format

See `data/eval_dataset.sample.json`.

Each record contains:

- `case_id`: stable evaluation identifier
- `ticket_ref`: source historical ticket reference
- `query_text`: text sent to the agent
- `query_type`: `historical_paraphrase`, `historical_verbatim`, or `synthetic_variant`
- `filters`: optional metadata filters for future retrieval API evaluation
- `notes`: optional evaluator notes

## Ground Truth Format

See `data/ground_truth.sample.json`.

Each record contains:

- `case_id`: links to dataset case
- `classification`: expected class label
- `module`: expected module
- `issue_category`: expected issue category
- `severity`: expected severity
- `expected_retrieval_refs`: ordered relevant historical ticket refs
- `rca`: expected RCA text
- `resolution`: expected resolution text
- `hallucination_constraints`: facts the answer must stay anchored to

## Running the Benchmarks

Start the agent service first. The current POC endpoint is:

- `POST http://localhost:8000/poc/resolve`

Install dependencies:

```powershell
pip install -r evaluation/requirements.txt
```

Run the evaluation:

```powershell
python evaluation/run_benchmarks.py \
  --dataset evaluation/data/eval_dataset.sample.json \
  --ground-truth evaluation/data/ground_truth.sample.json \
  --agent-url http://localhost:8000/poc/resolve \
  --output evaluation/outputs/latest_results.json
```

Generate the dashboard:

```powershell
python evaluation/generate_dashboard.py \
  --results evaluation/outputs/latest_results.json \
  --output evaluation/outputs/dashboard.html
```

## Metric Definitions

### Classification Accuracy

Exact match on `classification`.

### Retrieval Precision@5

For each case:

```text
precision@5 = relevant retrieved in top 5 / 5
```

The framework also reports hit-rate@5.

### RCA Accuracy

Text similarity score between predicted RCA and ground-truth RCA using normalized token F1.
An RCA is counted as accurate when score >= 0.75.

### Resolution Accuracy

Text similarity score between predicted resolution and ground-truth resolution using normalized token F1.
A resolution is counted as accurate when score >= 0.75.

### Hallucination Rate

The default heuristic marks a case hallucinated when any of the following are true:

- RCA similarity < 0.35 and no strong overlap with retrieved RCA evidence
- Resolution similarity < 0.35 and no strong overlap with retrieved resolution evidence
- Retrieved evidence set is empty but the agent returns confident RCA or resolution text

This is intentionally conservative and can later be replaced with an LLM judge.

## Suggested Thresholds

Based on the current architecture targets:

- Classification Accuracy: >= 0.85 for POC, >= 0.90 target
- Retrieval Precision@5: >= 0.80 target
- RCA Accuracy: >= 0.80 for pilot
- Resolution Accuracy: >= 0.85 for pilot
- Hallucination Rate: <= 0.05 target

## Notes

- The current sample dataset is small because the repository only includes six historical tickets.
- For reliable benchmarking, expand this to at least 50 paraphrased tickets as noted in the architecture document.
- The framework is service-oriented and can be pointed at a future standalone orchestrator or `rag_service` without code changes.