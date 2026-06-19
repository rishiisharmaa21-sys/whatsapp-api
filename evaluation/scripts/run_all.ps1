param(
    [string]$BaseUrl = "http://localhost:8000",
    [string]$Endpoint = "/poc/resolve"
)

python evaluation/scripts/classification_eval.py --base-url $BaseUrl --endpoint $Endpoint
python evaluation/scripts/retrieval_eval.py --base-url $BaseUrl --endpoint $Endpoint
python evaluation/scripts/rca_resolution_eval.py --base-url $BaseUrl --endpoint $Endpoint
python evaluation/scripts/full_benchmark.py --base-url $BaseUrl --endpoint $Endpoint
python evaluation/scripts/generate_dashboard.py --input evaluation/results/full_benchmark.json