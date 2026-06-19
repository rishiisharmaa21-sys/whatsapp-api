# PARIVESH Open-Source Monitoring Dashboard

This project now includes an open-source monitoring dashboard stack using:

- Prometheus (metrics scraping)
- Grafana (visualization)

If Docker is restricted, use the no-docker local mode described below.

## Where the config lives

- `deployment/monitoring/prometheus.yml`
- `deployment/monitoring/grafana/provisioning/datasources/datasource.yml`
- `deployment/monitoring/grafana/provisioning/dashboards/dashboards.yml`
- `deployment/monitoring/grafana/dashboards/parivesh.json`

## Start monitoring

Run the existing dev compose file:

```powershell
docker compose -f docker-compose.dev.yml up -d prometheus grafana
```

Or bring up the full stack:

```powershell
docker compose -f docker-compose.dev.yml up -d
```

## No-Docker mode (company-restricted environments)

Use a plain PowerShell script that probes service health endpoints and builds an HTML dashboard.

Files:

- `deployment/monitoring/no_docker/services.sample.json`
- `deployment/monitoring/no_docker/services.custom-ports.example.json`
- `deployment/monitoring/no_docker/generate_local_dashboard.ps1`

Run:

```powershell
powershell -ExecutionPolicy Bypass -File deployment/monitoring/no_docker/generate_local_dashboard.ps1
```

Optional with explicit paths:

```powershell
powershell -ExecutionPolicy Bypass -File deployment/monitoring/no_docker/generate_local_dashboard.ps1 \
	-ServicesConfig deployment/monitoring/no_docker/services.sample.json \
	-EvaluationResults evaluation/results/full_benchmark.json \
	-OutputJson deployment/monitoring/no_docker/local_report.json \
	-OutputHtml deployment/monitoring/no_docker/local_dashboard.html
```

### Use different ports

If your local ports are already in use:

1. Copy `deployment/monitoring/no_docker/services.custom-ports.example.json`
2. Update URLs to match your actual ports
3. Run with your custom config:

```powershell
powershell -ExecutionPolicy Bypass -File deployment/monitoring/no_docker/generate_local_dashboard.ps1 \
	-ServicesConfig deployment/monitoring/no_docker/services.custom-ports.example.json
```

POC default ports used in this repository:

- FastAPI: `8100`
- Spring facade: `8084`

Open the generated dashboard:

- `deployment/monitoring/no_docker/local_dashboard.html`

What this gives you:

- Service UP/DOWN matrix
- HTTP status and latency per service
- Optional quality summary from your evaluation benchmark output

What this does not replace:

- It is a lightweight fallback, not full time-series observability like Prometheus + Grafana.

## Access URLs

- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000

Grafana credentials (from compose):

- Username: `admin`
- Password: `admin123`

## Preloaded dashboard

Dashboard name: `PARIVESH Platform Monitoring`

Panels include:

- Services up
- Services scraped
- Average scrape duration
- Service health by job
- Service availability trend
- Metrics sample ingestion trend

## Important note

Application-level charts require each service to expose metrics endpoints:

- Python services: `/metrics`
- Spring services: `/actuator/prometheus`

If an endpoint is missing, the job will appear as down in Prometheus/Grafana until that service exposes metrics.