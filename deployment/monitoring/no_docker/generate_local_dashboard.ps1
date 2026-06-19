param(
    [string]$ServicesConfig = "deployment/monitoring/no_docker/services.sample.json",
    [string]$EvaluationResults = "evaluation/results/full_benchmark.json",
    [string]$OutputJson = "deployment/monitoring/no_docker/local_report.json",
    [string]$OutputHtml = "deployment/monitoring/no_docker/local_dashboard.html"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Test-ServiceEndpoint {
    param(
        [Parameter(Mandatory = $true)][pscustomobject]$Service
    )

    $method = if ($Service.method) { [string]$Service.method } else { "GET" }
    $expectedStatus = if ($Service.expected_status) { [int]$Service.expected_status } else { 200 }
    $timeoutSeconds = if ($Service.timeout_seconds) { [int]$Service.timeout_seconds } else { 4 }

    $start = Get-Date
    try {
        $response = Invoke-WebRequest -Uri ([string]$Service.url) -Method $method -TimeoutSec $timeoutSeconds -UseBasicParsing
        $latency = ((Get-Date) - $start).TotalMilliseconds
        return [pscustomobject]@{
            name = [string]$Service.name
            url = [string]$Service.url
            up = ($response.StatusCode -eq $expectedStatus)
            status_code = [int]$response.StatusCode
            latency_ms = [math]::Round($latency, 2)
            error = ""
        }
    }
    catch {
        $latency = ((Get-Date) - $start).TotalMilliseconds
        $statusCode = 0
        if ($_.Exception.Response -and $_.Exception.Response.StatusCode) {
            $statusCode = [int]$_.Exception.Response.StatusCode
        }
      $isExpectedHttpError = ($statusCode -ne 0 -and $statusCode -eq $expectedStatus)
        return [pscustomobject]@{
            name = [string]$Service.name
            url = [string]$Service.url
        up = $isExpectedHttpError
            status_code = $statusCode
            latency_ms = [math]::Round($latency, 2)
        error = if ($isExpectedHttpError) { "" } else { [string]$_.Exception.Message }
        }
    }
}

function Get-EvaluationSummary {
    param([string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        return [pscustomobject]@{}
    }

    $payload = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
    if (-not $payload.summary) {
        return [pscustomobject]@{}
    }

    return [pscustomobject]@{
        classification_accuracy = $payload.summary.classification_accuracy
        retrieval_precision_at_5 = $payload.summary.retrieval_precision_at_5
        rca_accuracy = $payload.summary.rca_accuracy
        resolution_accuracy = $payload.summary.resolution_accuracy
        hallucination_rate = $payload.summary.hallucination_rate
        average_response_confidence = $payload.summary.average_response_confidence
        total_cases = $payload.summary.total_cases
    }
}

function Get-PropValue {
  param(
    [Parameter(Mandatory = $true)]$Object,
    [Parameter(Mandatory = $true)][string]$Name
  )

  if ($null -eq $Object) {
    return $null
  }

  $prop = $Object.PSObject.Properties[$Name]
  if ($null -eq $prop) {
    return $null
  }

  return $prop.Value
}

function Format-Pct {
    param([object]$Value)
    if ($null -eq $Value -or $Value -eq "") {
        return "n/a"
    }
    return "{0:N1}%" -f ([double]$Value * 100)
}

$servicesConfigObj = Get-Content -LiteralPath $ServicesConfig -Raw | ConvertFrom-Json
$services = @()
foreach ($service in $servicesConfigObj.services) {
    $services += Test-ServiceEndpoint -Service $service
}

$checked = $services.Count
$upCount = @($services | Where-Object { $_.up }).Count
$downCount = $checked - $upCount
$avgLatency = if ($checked -gt 0) { [math]::Round((($services | Measure-Object -Property latency_ms -Average).Average), 2) } else { 0 }

$evalSummary = Get-EvaluationSummary -Path $EvaluationResults

$report = [pscustomobject]@{
    generated_at = (Get-Date).ToUniversalTime().ToString("o")
    services_checked = $checked
    services_up = $upCount
    services_down = $downCount
    avg_latency_ms = $avgLatency
    services = $services
    evaluation_summary = $evalSummary
}

$outputJsonDir = Split-Path -Path $OutputJson -Parent
if ($outputJsonDir -and -not (Test-Path -LiteralPath $outputJsonDir)) {
    New-Item -ItemType Directory -Path $outputJsonDir -Force | Out-Null
}

$outputHtmlDir = Split-Path -Path $OutputHtml -Parent
if ($outputHtmlDir -and -not (Test-Path -LiteralPath $outputHtmlDir)) {
    New-Item -ItemType Directory -Path $outputHtmlDir -Force | Out-Null
}

$report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $OutputJson -Encoding UTF8

$serviceRows = foreach ($item in $services) {
    $statusText = if ($item.up) { "UP" } else { "DOWN" }
    $statusColor = if ($item.up) { "#1d6f42" } else { "#b42318" }
    "<tr><td>$($item.name)</td><td>$($item.url)</td><td style='color:$statusColor;font-weight:700'>$statusText</td><td>$($item.status_code)</td><td>$($item.latency_ms)</td><td>$($item.error)</td></tr>"
}

$html = @"
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>PARIVESH Local Monitoring (No Docker)</title>
  <style>
    :root {
      --bg: #f4efe4;
      --panel: #fff9ef;
      --ink: #1f2937;
      --line: #e2d4b9;
      --muted: #6b7280;
    }
    body { margin: 0; background: var(--bg); color: var(--ink); font-family: Georgia, "Times New Roman", serif; }
    .wrap { max-width: 1180px; margin: 0 auto; padding: 24px; }
    .hero, .panel { background: var(--panel); border: 1px solid var(--line); border-radius: 16px; padding: 16px 18px; margin-bottom: 14px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; }
    .card { border: 1px solid var(--line); border-radius: 12px; padding: 12px; background: #fffdf8; }
    .k { font-size: 12px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }
    .v { font-size: 24px; margin-top: 4px; }
    table { width: 100%; border-collapse: collapse; }
    th, td { text-align: left; padding: 10px; border-bottom: 1px solid var(--line); font-size: 14px; }
    th { font-size: 12px; letter-spacing: 0.07em; text-transform: uppercase; color: var(--muted); }
    .muted { color: var(--muted); }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="hero">
      <h1>PARIVESH Local Monitoring Dashboard (No Docker)</h1>
      <div class="muted">Generated at: $($report.generated_at)</div>
      <div class="muted">Mode: HTTP health probes + optional evaluation quality summary</div>
    </div>

    <div class="panel">
      <h2>Service Health</h2>
      <div class="grid">
        <div class="card"><div class="k">Services Checked</div><div class="v">$($report.services_checked)</div></div>
        <div class="card"><div class="k">Services Up</div><div class="v">$($report.services_up)</div></div>
        <div class="card"><div class="k">Services Down</div><div class="v">$($report.services_down)</div></div>
        <div class="card"><div class="k">Avg Latency (ms)</div><div class="v">$($report.avg_latency_ms)</div></div>
      </div>
      <table>
        <thead>
          <tr><th>Service</th><th>URL</th><th>Status</th><th>HTTP</th><th>Latency (ms)</th><th>Error</th></tr>
        </thead>
        <tbody>
          $($serviceRows -join "`n")
        </tbody>
      </table>
    </div>

    <div class="panel">
      <h2>Agent Quality Summary (from evaluation output)</h2>
      <div class="grid">
        <div class="card"><div class="k">Classification Accuracy</div><div class="v">$(Format-Pct (Get-PropValue -Object $evalSummary -Name 'classification_accuracy'))</div></div>
        <div class="card"><div class="k">Retrieval Precision@5</div><div class="v">$(Format-Pct (Get-PropValue -Object $evalSummary -Name 'retrieval_precision_at_5'))</div></div>
        <div class="card"><div class="k">RCA Accuracy</div><div class="v">$(Format-Pct (Get-PropValue -Object $evalSummary -Name 'rca_accuracy'))</div></div>
        <div class="card"><div class="k">Resolution Accuracy</div><div class="v">$(Format-Pct (Get-PropValue -Object $evalSummary -Name 'resolution_accuracy'))</div></div>
        <div class="card"><div class="k">Hallucination Rate</div><div class="v">$(Format-Pct (Get-PropValue -Object $evalSummary -Name 'hallucination_rate'))</div></div>
        <div class="card"><div class="k">Avg Response Confidence</div><div class="v">$(Format-Pct (Get-PropValue -Object $evalSummary -Name 'average_response_confidence'))</div></div>
      </div>
      <div class="muted">Total evaluated cases: $(Get-PropValue -Object $evalSummary -Name 'total_cases')</div>
    </div>
  </div>
</body>
</html>
"@

$html | Set-Content -LiteralPath $OutputHtml -Encoding UTF8

Write-Host "No-docker monitoring dashboard generated"
Write-Host "Report JSON: $OutputJson"
Write-Host "Dashboard HTML: $OutputHtml"
Write-Host "Services up: $($report.services_up)/$($report.services_checked)"
