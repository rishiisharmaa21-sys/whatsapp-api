from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _http_probe(url: str, method: str, expected_status: int, timeout_seconds: float) -> dict[str, Any]:
    started = time.perf_counter()
    request = urllib.request.Request(url=url, method=method.upper())
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            latency_ms = (time.perf_counter() - started) * 1000
            body = response.read(1024).decode("utf-8", errors="replace")
            is_ok = response.status == expected_status
            return {
                "up": is_ok,
                "status_code": response.status,
                "latency_ms": round(latency_ms, 2),
                "error": "",
                "body_preview": body[:180],
            }
    except urllib.error.HTTPError as err:
        latency_ms = (time.perf_counter() - started) * 1000
        return {
            "up": False,
            "status_code": err.code,
            "latency_ms": round(latency_ms, 2),
            "error": f"HTTPError: {err}",
            "body_preview": "",
        }
    except Exception as err:  # noqa: BLE001
        latency_ms = (time.perf_counter() - started) * 1000
        return {
            "up": False,
            "status_code": 0,
            "latency_ms": round(latency_ms, 2),
            "error": str(err),
            "body_preview": "",
        }


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_eval_summary(path: Path | None) -> dict[str, Any]:
    if path is None or not path.exists():
        return {}
    payload = _load_json(path)
    summary = payload.get("summary", {})
    return {
        "classification_accuracy": summary.get("classification_accuracy"),
        "retrieval_precision_at_5": summary.get("retrieval_precision_at_5"),
        "rca_accuracy": summary.get("rca_accuracy"),
        "resolution_accuracy": summary.get("resolution_accuracy"),
        "hallucination_rate": summary.get("hallucination_rate"),
        "average_response_confidence": summary.get("average_response_confidence"),
        "total_cases": summary.get("total_cases"),
    }


def _render_html(report: dict[str, Any]) -> str:
    services_rows = []
    for item in report["services"]:
        status_text = "UP" if item["up"] else "DOWN"
        status_color = "#1d6f42" if item["up"] else "#b42318"
        services_rows.append(
            "<tr>"
            f"<td>{item['name']}</td>"
            f"<td>{item['url']}</td>"
            f"<td style='color:{status_color};font-weight:700'>{status_text}</td>"
            f"<td>{item['status_code']}</td>"
            f"<td>{item['latency_ms']:.2f}</td>"
            f"<td>{item['error']}</td>"
            "</tr>"
        )

    eval_summary = report.get("evaluation_summary", {})
    def _pct(key: str) -> str:
        value = eval_summary.get(key)
        if value is None:
            return "n/a"
        return f"{value * 100:.1f}%"

    return f"""<!doctype html>
<html lang=\"en\">
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>PARIVESH Local Monitoring (No Docker)</title>
  <style>
    :root {{
      --bg: #f4efe4;
      --panel: #fff9ef;
      --ink: #1f2937;
      --line: #e2d4b9;
      --muted: #6b7280;
    }}
    body {{ margin: 0; background: var(--bg); color: var(--ink); font-family: Georgia, \"Times New Roman\", serif; }}
    .wrap {{ max-width: 1180px; margin: 0 auto; padding: 24px; }}
    .hero, .panel {{ background: var(--panel); border: 1px solid var(--line); border-radius: 16px; padding: 16px 18px; margin-bottom: 14px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; }}
    .card {{ border: 1px solid var(--line); border-radius: 12px; padding: 12px; background: #fffdf8; }}
    .k {{ font-size: 12px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }}
    .v {{ font-size: 24px; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ text-align: left; padding: 10px; border-bottom: 1px solid var(--line); font-size: 14px; }}
    th {{ font-size: 12px; letter-spacing: 0.07em; text-transform: uppercase; color: var(--muted); }}
    .muted {{ color: var(--muted); }}
  </style>
</head>
<body>
  <div class=\"wrap\">
    <div class=\"hero\">
      <h1>PARIVESH Local Monitoring Dashboard (No Docker)</h1>
      <div class=\"muted\">Generated at: {report['generated_at']}</div>
      <div class=\"muted\">Mode: HTTP health probes + optional evaluation quality summary</div>
    </div>

    <div class=\"panel\">
      <h2>Service Health</h2>
      <div class=\"grid\">
        <div class=\"card\"><div class=\"k\">Services Checked</div><div class=\"v\">{report['services_checked']}</div></div>
        <div class=\"card\"><div class=\"k\">Services Up</div><div class=\"v\">{report['services_up']}</div></div>
        <div class=\"card\"><div class=\"k\">Services Down</div><div class=\"v\">{report['services_down']}</div></div>
        <div class=\"card\"><div class=\"k\">Avg Latency (ms)</div><div class=\"v\">{report['avg_latency_ms']:.2f}</div></div>
      </div>
      <table>
        <thead>
          <tr><th>Service</th><th>URL</th><th>Status</th><th>HTTP</th><th>Latency (ms)</th><th>Error</th></tr>
        </thead>
        <tbody>
          {''.join(services_rows)}
        </tbody>
      </table>
    </div>

    <div class=\"panel\">
      <h2>Agent Quality Summary (from evaluation output)</h2>
      <div class=\"grid\">
        <div class=\"card\"><div class=\"k\">Classification Accuracy</div><div class=\"v\">{_pct('classification_accuracy')}</div></div>
        <div class=\"card\"><div class=\"k\">Retrieval Precision@5</div><div class=\"v\">{_pct('retrieval_precision_at_5')}</div></div>
        <div class=\"card\"><div class=\"k\">RCA Accuracy</div><div class=\"v\">{_pct('rca_accuracy')}</div></div>
        <div class=\"card\"><div class=\"k\">Resolution Accuracy</div><div class=\"v\">{_pct('resolution_accuracy')}</div></div>
        <div class=\"card\"><div class=\"k\">Hallucination Rate</div><div class=\"v\">{_pct('hallucination_rate')}</div></div>
        <div class=\"card\"><div class=\"k\">Avg Response Confidence</div><div class=\"v\">{_pct('average_response_confidence')}</div></div>
      </div>
      <div class=\"muted\">Total evaluated cases: {eval_summary.get('total_cases', 'n/a')}</div>
    </div>
  </div>
</body>
</html>
"""


def _build_report(services_config: dict[str, Any], eval_summary: dict[str, Any]) -> dict[str, Any]:
    services = []
    for service in services_config.get("services", []):
        probe = _http_probe(
            url=service["url"],
            method=service.get("method", "GET"),
            expected_status=int(service.get("expected_status", 200)),
            timeout_seconds=float(service.get("timeout_seconds", 4)),
        )
        services.append(
            {
                "name": service["name"],
                "url": service["url"],
                **probe,
            }
        )

    checked = len(services)
    up_count = sum(1 for item in services if item["up"])
    down_count = checked - up_count
    avg_latency = sum(item["latency_ms"] for item in services) / checked if checked else 0.0

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "services_checked": checked,
        "services_up": up_count,
        "services_down": down_count,
        "avg_latency_ms": round(avg_latency, 2),
        "services": services,
        "evaluation_summary": eval_summary,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate local no-docker PARIVESH monitoring dashboard.")
    parser.add_argument(
        "--services-config",
        default="deployment/monitoring/no_docker/services.sample.json",
        help="Path to JSON file listing services/endpoints to probe.",
    )
    parser.add_argument(
        "--evaluation-results",
        default="evaluation/results/full_benchmark.json",
        help="Optional path to evaluation results JSON for quality metrics.",
    )
    parser.add_argument(
        "--output-json",
        default="deployment/monitoring/no_docker/local_report.json",
        help="Path to write structured monitoring report JSON.",
    )
    parser.add_argument(
        "--output-html",
        default="deployment/monitoring/no_docker/local_dashboard.html",
        help="Path to write generated HTML dashboard.",
    )
    args = parser.parse_args()

    services_config_path = Path(args.services_config)
    eval_path = Path(args.evaluation_results)
    out_json_path = Path(args.output_json)
    out_html_path = Path(args.output_html)

    services_config = _load_json(services_config_path)
    eval_summary = _load_eval_summary(eval_path)
    report = _build_report(services_config, eval_summary)

    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    out_json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    out_html_path.parent.mkdir(parents=True, exist_ok=True)
    out_html_path.write_text(_render_html(report), encoding="utf-8")

    print("No-docker monitoring dashboard generated")
    print(f"Report JSON: {out_json_path}")
    print(f"Dashboard HTML: {out_html_path}")
    print(f"Services up: {report['services_up']}/{report['services_checked']}")


if __name__ == "__main__":
    main()