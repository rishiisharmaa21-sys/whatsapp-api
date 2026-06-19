<#
.SYNOPSIS
  PARIVESH Ticket Dashboard - standalone HTTP server + live HTML dashboard.
#>

param(
  [int]$Port = 19000,
  [string]$StoreFile = "deployment/ticket_dashboard/tickets_store.json",
  [string]$MongoUri = $env:MONGO_URI,
  [string]$AgentHealthUrl = "",
  [string]$WhatsAppApiBaseUrl = "",
  [string]$WhatsAppGraphVersion = "",
  [string]$WhatsAppAccessToken = $env:WHATSAPP_ACCESS_TOKEN,
  [string]$WhatsAppPhoneNumberId = $env:WHATSAPP_PHONE_NUMBER_ID
)

$ErrorActionPreference = "Continue"

if ([string]::IsNullOrWhiteSpace($AgentHealthUrl)) { $AgentHealthUrl = if ($env:AI_AGENT_HEALTH_URL) { $env:AI_AGENT_HEALTH_URL } else { "http://localhost:8100/health" } }
if ([string]::IsNullOrWhiteSpace($WhatsAppApiBaseUrl)) { $WhatsAppApiBaseUrl = if ($env:WHATSAPP_API_BASE_URL) { $env:WHATSAPP_API_BASE_URL } else { "https://graph.facebook.com" } }
if ([string]::IsNullOrWhiteSpace($WhatsAppGraphVersion)) { $WhatsAppGraphVersion = if ($env:WHATSAPP_GRAPH_VERSION) { $env:WHATSAPP_GRAPH_VERSION } else { "v20.0" } }
if ([string]::IsNullOrWhiteSpace($MongoUri)) { $MongoUri = if ($env:MONGODB_URI) { $env:MONGODB_URI } else { "mongodb://parivesh:localdev_password@localhost:27018/parivesh_support?authSource=admin" } }

function Coalesce($a, $b) { if ($null -ne $a -and "$a" -ne "") { $a } else { $b } }

function Get-DefaultSettings {
  [pscustomobject]@{
    selected_model = if ($env:GEMINI_MODEL) { $env:GEMINI_MODEL } else { "gemini-2.5-flash-lite" }
    agent_health = [pscustomobject]@{ up = $false; status_code = 0; latency_ms = 0; checked_at = ""; error = "Not checked yet" }
  }
}

function Get-NormalizedPhone([string]$value) {
  if ([string]::IsNullOrWhiteSpace($value)) { return "" }
  $digits = (($value -replace "[^0-9+]", "").Trim())
  if ($digits.StartsWith("+")) { $digits = "+" + ($digits.Substring(1) -replace "[^0-9]", "") }
  else { $digits = $digits -replace "[^0-9]", "" }
  if ((($digits -replace "[^0-9]", "").Length) -lt 10) { return "" }
  return $digits
}

function Ensure-StoreShape($store) {
  if ($null -eq $store) {
    $store = [pscustomobject]@{ tickets = @(); seq = 0; settings = (Get-DefaultSettings) }
  }
  if ($null -eq $store.PSObject.Properties['tickets']) { $store | Add-Member -NotePropertyName tickets -NotePropertyValue @() }
  if ($null -eq $store.PSObject.Properties['seq']) { $store | Add-Member -NotePropertyName seq -NotePropertyValue 0 }
  if ($null -eq $store.PSObject.Properties['settings']) {
    $store | Add-Member -NotePropertyName settings -NotePropertyValue (Get-DefaultSettings)
  }
  if ($null -eq $store.settings.PSObject.Properties['selected_model'] -or [string]::IsNullOrWhiteSpace("$($store.settings.selected_model)")) {
    $store.settings.selected_model = (Get-DefaultSettings).selected_model
  }
  if ($null -eq $store.settings.PSObject.Properties['agent_health']) {
    $store.settings | Add-Member -NotePropertyName agent_health -NotePropertyValue (Get-DefaultSettings).agent_health
  }

  foreach ($t in @($store.tickets)) {
    if ($null -eq $t.PSObject.Properties['messages']) { $t | Add-Member -NotePropertyName messages -NotePropertyValue @() }
    if ($null -eq $t.PSObject.Properties['attachments']) { $t | Add-Member -NotePropertyName attachments -NotePropertyValue @() }
    if ($null -eq $t.PSObject.Properties['notes']) { $t | Add-Member -NotePropertyName notes -NotePropertyValue "" }
    if ($null -eq $t.PSObject.Properties['metadata']) { $t | Add-Member -NotePropertyName metadata -NotePropertyValue ([pscustomobject]@{ selected_model = $store.settings.selected_model }) }
    if ($null -eq $t.PSObject.Properties['whatsapp_recipient']) { $t | Add-Member -NotePropertyName whatsapp_recipient -NotePropertyValue "" }
    if ($t.channel -eq "WHATSAPP" -and [string]::IsNullOrWhiteSpace("$($t.whatsapp_recipient)")) {
      $t.whatsapp_recipient = Get-NormalizedPhone "$($t.submitted_by)"
    }
  }
  return $store
}

function Get-AgentHealth {
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  try {
    $resp = Invoke-WebRequest -Uri $AgentHealthUrl -Method Get -TimeoutSec 4 -UseBasicParsing
    $sw.Stop()
    [pscustomobject]@{
      up = $true
      status_code = [int]$resp.StatusCode
      latency_ms = [math]::Round($sw.Elapsed.TotalMilliseconds, 2)
      checked_at = (Get-Date).ToString("o")
      error = ""
    }
  } catch {
    $sw.Stop()
    $statusCode = 0
    try { if ($_.Exception.Response) { $statusCode = [int]$_.Exception.Response.StatusCode } } catch {}
    [pscustomobject]@{
      up = $false
      status_code = $statusCode
      latency_ms = [math]::Round($sw.Elapsed.TotalMilliseconds, 2)
      checked_at = (Get-Date).ToString("o")
      error = "$($_.Exception.Message)"
    }
  }
}

function Get-WhatsAppBaseUrl { ($WhatsAppApiBaseUrl.TrimEnd('/') + '/' + $WhatsAppGraphVersion) }

function Send-WhatsAppTextReply {
  param([string]$RecipientPhone, [string]$MessageText)

  if ([string]::IsNullOrWhiteSpace($RecipientPhone) -or [string]::IsNullOrWhiteSpace($MessageText)) {
    return [pscustomobject]@{ success = $false; reason = "Recipient phone or message text missing." }
  }
  if ([string]::IsNullOrWhiteSpace($WhatsAppAccessToken) -or [string]::IsNullOrWhiteSpace($WhatsAppPhoneNumberId)) {
    return [pscustomobject]@{ success = $false; reason = "WhatsApp credentials are not configured on dashboard server." }
  }

  try {
    Invoke-RestMethod -Method Post -Uri ((Get-WhatsAppBaseUrl) + "/$WhatsAppPhoneNumberId/messages") -Headers @{ Authorization = "Bearer $WhatsAppAccessToken" } -ContentType "application/json" -Body (@{
      messaging_product = "whatsapp"
      to = $RecipientPhone
      type = "text"
      text = @{ preview_url = $false; body = $MessageText }
    } | ConvertTo-Json -Depth 8) | Out-Null
    return [pscustomobject]@{ success = $true; reason = "WhatsApp reply sent." }
  } catch {
    return [pscustomobject]@{ success = $false; reason = $_.Exception.Message }
  }
}

function Invoke-MongoSync {
  param($store)

  if ([string]::IsNullOrWhiteSpace($MongoUri)) { return }
  if (-not (Get-Command mongosh -ErrorAction SilentlyContinue)) { return }

  $tmpScript = [System.IO.Path]::Combine([System.IO.Path]::GetTempPath(), ([System.Guid]::NewGuid().ToString() + ".js"))
  $ticketsJson = @($store.tickets) | ConvertTo-Json -Depth 20 -Compress
  $selectedModel = "$($store.settings.selected_model)" -replace "'", "\\'"
  $escapedTickets = $ticketsJson.Replace("\\", "\\\\").Replace("'", "\\'")

  $js = @"
const tickets = JSON.parse('$escapedTickets');
const selectedModel = '$selectedModel';
function toDate(v) { return v ? new Date(v) : v; }
function normalize(doc) {
  ['sla_due_at','resolved_at','created_at','updated_at'].forEach(function(k) { if (doc[k]) doc[k] = toDate(doc[k]); });
  if (Array.isArray(doc.messages)) doc.messages = doc.messages.map(function(m) { if (m.created_at) m.created_at = toDate(m.created_at); return m; });
  if (Array.isArray(doc.attachments)) doc.attachments = doc.attachments.map(function(a) { if (a.uploaded_at) a.uploaded_at = toDate(a.uploaded_at); return a; });
  return doc;
}
tickets.forEach(function(t) { db.tickets.replaceOne({ ticket_number: t.ticket_number }, normalize(t), { upsert: true }); });
db.dashboard_state.updateOne(
  { key: 'ticket-dashboard' },
  { `$set: { key: 'ticket-dashboard', selected_model: selectedModel, synced_at: new Date() } },
  { upsert: true }
);
"@

  Set-Content -LiteralPath $tmpScript -Value $js -Encoding UTF8
  try {
    & mongosh $MongoUri --quiet --file $tmpScript | Out-Null
  } finally {
    Remove-Item -LiteralPath $tmpScript -Force -ErrorAction SilentlyContinue
  }
}

function Load-Store {
  if (Test-Path -LiteralPath $StoreFile) {
    try {
      $raw = Get-Content -LiteralPath $StoreFile -Raw -Encoding UTF8 | ConvertFrom-Json
      return (Ensure-StoreShape $raw)
    } catch {}
  }
  return (Ensure-StoreShape ([pscustomobject]@{ tickets = @(); seq = 0; settings = (Get-DefaultSettings) }))
}

function Save-Store($store) {
  $store = Ensure-StoreShape $store
  $dir = Split-Path $StoreFile -Parent
  if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
  $store | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $StoreFile -Encoding UTF8
  Invoke-MongoSync $store
}

function New-Ticket {
  param(
    $store,
    [string]$title,
    [string]$description,
    [string]$channel = "API",
    [string]$userType = "PROJECT_PROPONENT",
    [string]$proposalId = "",
    [string]$priority = "AUTO",
    [string]$category = "AUTO",
    [string]$submittedBy = ""
  )

  $store.seq = [int]$store.seq + 1
  $ticketNo = "TKT-" + (Get-Date -Format "yyyyMMdd") + "-" + ([string]$store.seq).PadLeft(4, "0")
  $pr = if ($priority -and $priority -ne "AUTO") { $priority } else { "MEDIUM" }
  $cat = if ($category -and $category -ne "AUTO") { $category } else { "TECHNICAL" }
  $slaH = switch ($pr) { "CRITICAL" { 2 } "HIGH" { 4 } "MEDIUM" { 8 } default { 24 } }
  $recipient = if ($channel.ToUpper() -eq "WHATSAPP") { Get-NormalizedPhone $submittedBy } else { "" }

  $t = [pscustomobject]@{
    id = [System.Guid]::NewGuid().ToString()
    ticket_number = $ticketNo
    channel = $channel.ToUpper()
    status = "OPEN"
    priority = $pr
    category = $cat
    title = $title
    description = $description
    proposal_id = $proposalId
    user_type = $userType
    submitted_by = $submittedBy
    whatsapp_recipient = $recipient
    resolution_mode = "AI"
    confidence_score = 0
    sla_due_at = (Get-Date).AddHours($slaH).ToString("o")
    sla_hours = $slaH
    created_at = (Get-Date).ToString("o")
    updated_at = (Get-Date).ToString("o")
    resolved_at = ""
    notes = ""
    metadata = [pscustomobject]@{ selected_model = $store.settings.selected_model }
    messages = @([pscustomobject]@{ sender_type = "USER"; sender_id = $submittedBy; content = $description; content_type = "TEXT"; attachments = @(); is_internal = $false; created_at = (Get-Date).ToString("o") })
    attachments = @()
  }

  $store.tickets += $t
  Save-Store $store
  return $t
}

function Add-TicketMessage {
  param($store, [string]$id, [string]$senderType, [string]$content, $attachments = @(), [bool]$internal = $false)

  foreach ($t in $store.tickets) {
    if ($t.id -ne $id) { continue }
    $m = [pscustomobject]@{
      sender_type = $senderType
      sender_id = "dashboard"
      content = $content
      content_type = "TEXT"
      attachments = @($attachments)
      is_internal = $internal
      created_at = (Get-Date).ToString("o")
    }
    $t.messages += $m
    return $m
  }
  return $null
}

function Add-TicketAttachment {
  param($store, [string]$id, [string]$fileName, [string]$mimeType, [string]$contentBase64)

  foreach ($t in $store.tickets) {
    if ($t.id -ne $id) { continue }
    $a = [pscustomobject]@{
      filename = $fileName
      mime_type = $mimeType
      content_base64 = $contentBase64
      file_size_bytes = if ($contentBase64) { [Math]::Round(([Convert]::FromBase64String($contentBase64)).Length) } else { 0 }
      uploaded_at = (Get-Date).ToString("o")
    }
    $t.attachments += $a
    return $a
  }
  return $null
}

function Add-TicketReply {
  param($store, [string]$id, [string]$replyText, [string]$sendMode = "INTERNAL", [string]$replyPhone = "", $attachments = @())

  foreach ($t in $store.tickets) {
    if ($t.id -ne $id) { continue }

    $msg = Add-TicketMessage -store $store -id $id -senderType "AGENT" -content $replyText -attachments $attachments -internal $false
    if ($null -eq $msg) { return $null }

    foreach ($a in @($attachments)) {
      Add-TicketAttachment -store $store -id $id -fileName $a.file_name -mimeType $a.mime_type -contentBase64 $a.content_base64 | Out-Null
    }

    if ($t.channel -eq "WHATSAPP" -and $sendMode -ne "INTERNAL") {
      $raw = ""
      if (-not [string]::IsNullOrWhiteSpace($replyPhone)) { $raw = $replyPhone }
      elseif (-not [string]::IsNullOrWhiteSpace("$($t.whatsapp_recipient)")) { $raw = "$($t.whatsapp_recipient)" }
      else { $raw = "$($t.submitted_by)" }

      $recipient = Get-NormalizedPhone $raw
      if (-not [string]::IsNullOrWhiteSpace($recipient)) {
        $t.whatsapp_recipient = $recipient
        $result = Send-WhatsAppTextReply -RecipientPhone $recipient -MessageText $replyText
        $t.notes = if ($result.success) { $result.reason } else { "WhatsApp reply not sent: $($result.reason)" }
      } else {
        $t.notes = "WhatsApp reply not sent: recipient phone number is missing or invalid."
      }
    }

    $t.updated_at = (Get-Date).ToString("o")
    Save-Store $store
    return $t
  }
  return $null
}

function Update-TicketStatus {
  param($store, [string]$id, [string]$status)

  foreach ($t in $store.tickets) {
    if ($t.id -ne $id) { continue }
    $t.status = $status
    if ($status -in @("RESOLVED", "CLOSED") -and [string]::IsNullOrWhiteSpace("$($t.resolved_at)")) {
      $t.resolved_at = (Get-Date).ToString("o")
    }
    $t.updated_at = (Get-Date).ToString("o")
    Save-Store $store
    return $t
  }
  return $null
}

function Seed-Data($store) {
  if (@($store.tickets).Count -gt 0) { return $store }

  $seeds = @(
    ,@("Unable to submit Form-1 for EC/2026/12345", "Seeing ERR-5042 during upload. File is 15 MB PDF.", "WHATSAPP", "PROJECT_PROPONENT", "EC/2026/12345", "919876543210"),
    ,@("Payment done but receipt not generated FC/2026/54321", "Paid INR 5000 fee but portal still shows payment pending.", "HELPDESK", "PROJECT_PROPONENT", "FC/2026/54321", "Operator A"),
    ,@("Consultant cannot access CRZ module", "Consultant mapped to project but CRZ module not visible.", "EMAIL", "CONSULTANT", "", "consultant@example.com")
  )

  foreach ($s in $seeds) {
    New-Ticket -store $store -title $s[0] -description $s[1] -channel $s[2] -userType $s[3] -proposalId $s[4] -submittedBy $s[5] | Out-Null
    $store = Load-Store
  }

  return Load-Store
}

function Build-DashboardHtml($store) {
  $store = Ensure-StoreShape $store
  $tickets = @($store.tickets)

  $total = $tickets.Count
  $open = @($tickets | Where-Object { $_.status -eq "OPEN" }).Count
  $resolved = @($tickets | Where-Object { $_.status -in @("RESOLVED", "CLOSED") }).Count
  $overdue30 = @($tickets | Where-Object { try { [datetime]::Parse($_.created_at) -lt (Get-Date).AddDays(-30) -and $_.status -notin @("RESOLVED", "CLOSED") } catch { $false } }).Count
  $high = @($tickets | Where-Object { $_.priority -eq "HIGH" }).Count
  $med = @($tickets | Where-Object { $_.priority -eq "MEDIUM" }).Count
  $low = @($tickets | Where-Object { $_.priority -eq "LOW" }).Count
  $inprog = @($tickets | Where-Object { $_.status -eq "IN_PROGRESS" }).Count
  $escalated = @($tickets | Where-Object { $_.status -eq "ESCALATED" }).Count

  $agent = Get-AgentHealth
  $store.settings.agent_health = $agent
  Save-Store $store

  $agentClass = if ($agent.up) { "status-pill" } else { "warn-pill" }
  $agentText = if ($agent.up) { "AI agent online" } else { "AI agent offline" }

  $modelOptions = ""
  foreach ($m in @("gemini-2.5-flash-lite","gemini-2.0-flash","gemini-1.5-pro")) {
    $sel = if ($m -eq $store.settings.selected_model) { " selected" } else { "" }
    $modelOptions += "<option value='$m'$sel>$m</option>"
  }

  $rows = ""
  foreach ($t in $tickets) {
    $created = try { [datetime]::Parse($t.created_at).ToString("dd-MMM HH:mm") } catch { "" }
    $mc = @($t.messages).Count
    $ac = @($t.attachments).Count
    $chip = switch ($t.status) {
      "OPEN" { "background:#fff0ee;color:#b9382d" }
      "IN_PROGRESS" { "background:#fff5d8;color:#9b670d" }
      "RESOLVED" { "background:#e6f7eb;color:#17683f" }
      "CLOSED" { "background:#eef2f4;color:#425466" }
      "ESCALATED" { "background:#eee8fb;color:#6d45b5" }
      default { "background:#eef2f4;color:#425466" }
    }
    $rows += "<tr data-id='$($t.id)' data-priority='$($t.priority)' data-status='$($t.status)' data-channel='$($t.channel)' onclick='selectTicket(`"$($t.id)`")'>"
    $rows += "<td class='mono'>$($t.ticket_number)</td><td>$($t.channel)</td><td>$($t.title)</td>"
    $rows += "<td><span class='status-chip' style='$chip'>$($t.status)</span></td><td>$($t.priority)</td>"
    $rows += "<td>$($t.metadata.selected_model)</td><td>$mc</td><td>$ac</td><td>$created</td></tr>"
  }

  $ticketsJson = $tickets | ConvertTo-Json -Depth 18 -Compress
  $settingsJson = $store.settings | ConvertTo-Json -Depth 10 -Compress

  return @"
<!doctype html><html lang='en'><head>
<meta charset='utf-8'/><meta name='viewport' content='width=device-width,initial-scale=1'/>
<title>PARIVESH L1 Agent Operations</title>
<style>
:root{--bg:#eef4f1;--surface:#ffffff;--line:#dce6ea;--ink:#0b1f3a;--muted:#6c7b93;--brand:#1f7a45;--nav:#192742;--bad:#da2f2f;--good:#16a34a;--shadow:0 14px 34px rgba(10,35,66,.06)}
*{box-sizing:border-box}
body{margin:0;background:linear-gradient(180deg,#f5f8f6 0%,#ecf2f0 100%);font-family:Bahnschrift,'Trebuchet MS',Verdana,sans-serif;color:var(--ink)}
.topbar{background:#fff;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center;padding:10px 16px}
.brand{display:flex;gap:10px;align-items:center}.parivesh-logo{height:48px;width:auto;margin-right:12px}
.wrap{max-width:1420px;margin:0 auto;padding:18px}
.hero h1{margin:6px 0;font-size:42px}.eyebrow{font-size:12px;color:#7890a8;letter-spacing:.14em;text-transform:uppercase}
.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:12px 0}
.card{background:var(--surface);border:1px solid var(--line);border-radius:20px;padding:14px;box-shadow:var(--shadow)}
.card .k{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:#7f8fa7}.card .v{font-size:42px;font-weight:800;margin-top:8px}
.v.good{color:var(--good)}.v.bad{color:var(--bad)}
.layout{display:grid;grid-template-columns:360px 1fr;gap:14px}.stack{display:grid;gap:14px}
.panel{background:#fff;border:1px solid var(--line);border-radius:20px;padding:14px;box-shadow:var(--shadow)}
.panel h2{margin:0 0 10px;font-size:16px;text-transform:uppercase;color:#465f7f;letter-spacing:.04em}
.fg{display:grid;grid-template-columns:1fr 1fr;gap:10px}
label{font-size:11px;color:#7b8ea7;display:block;margin-bottom:5px;letter-spacing:.08em;text-transform:uppercase;font-weight:700}
input,textarea,select{width:100%;padding:9px;border:1px solid #d5e1e7;border-radius:10px;background:#fbfdfd}
textarea{min-height:74px;resize:vertical}
.btn{background:var(--brand);color:#fff;border:none;padding:9px 16px;border-radius:10px;font-weight:700;cursor:pointer}
.btn2{background:#f3f7fa;color:#2e435f;border:1px solid #d5e1e7;padding:9px 16px;border-radius:10px;font-weight:700;cursor:pointer}
.filters{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}.filters select,.filters input{width:auto;min-width:132px}
.table-shell{max-height:320px;overflow:auto;border:1px solid #e5edf2;border-radius:12px}
table{width:100%;border-collapse:collapse}th,td{padding:9px 10px;border-bottom:1px solid #e7eef3;text-align:left}
th{font-size:11px;color:#7890a8;letter-spacing:.08em;text-transform:uppercase;background:#f6fafc;position:sticky;top:0}
tr:hover{background:#f3faf7}.mono{font-family:Consolas,monospace;font-size:12px}
.status-chip{padding:4px 8px;border-radius:999px;font-size:12px;font-weight:700;display:inline-block}
.ticket-detail{border:1px solid #dce6ea;background:#fbfdfd;border-radius:14px;padding:14px}.detail-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}
.conversation{max-height:260px;overflow:auto;display:grid;gap:8px;margin-top:8px}.bubble{border:1px solid #dce6ea;border-radius:12px;padding:10px;background:#fff}
.bubble.user{background:#ecf7ff}.bubble.agent{background:#ecfdf5}.bubble.system{background:#f8fbfe}.meta{font-size:11px;color:var(--muted);margin-top:4px}
.attachment-preview{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin-top:8px}.attachment-card{border:1px dashed #cfdae2;border-radius:10px;padding:8px}
.attachment-card img{width:100%;height:96px;object-fit:cover;border-radius:6px}
.status-pill,.warn-pill{font-size:12px;padding:6px 10px;border-radius:999px;font-weight:700;display:inline-block}.status-pill{background:#d9fbe6;color:#0f5132}.warn-pill{background:#fde8cf;color:#8a3f00}
#toast{display:none;position:fixed;bottom:20px;right:20px;background:#1d6f42;color:#fff;padding:10px 18px;border-radius:10px;box-shadow:0 4px 12px rgba(0,0,0,.15)}
@media (max-width:1200px){.cards{grid-template-columns:1fr 1fr}.layout{grid-template-columns:1fr}}
@media (max-width:760px){.cards{grid-template-columns:1fr}.fg,.detail-grid{grid-template-columns:1fr}.hero h1{font-size:32px}}
</style></head><body>
<div class='topbar'>
  <div class='brand'><img src='https://parivesh.nic.in/assests/img/logo-new.svg' alt='Parivesh Logo' class='parivesh-logo'/><div><div style='font-size:12px;font-weight:700;color:#1f7a45'>PARIVESH | Ministry of Environment, Forest and Climate Change</div><div style='font-size:11px;color:#6c7b93'>L1 operations control room</div></div></div>
  <div style='display:flex;gap:8px;align-items:center'><span style='font-size:12px;padding:7px 10px;border:1px solid var(--line);border-radius:999px;background:#f6faf8'>Dashboard</span><span style='font-size:12px;padding:7px 10px;border:1px solid var(--line);border-radius:999px;background:#f6faf8'>Tickets</span><span style='font-size:12px;padding:7px 10px;border:1px solid var(--line);border-radius:999px;background:#f6faf8'>Analytics</span><span style='font-size:12px;padding:7px 10px;border-radius:999px;background:#192742;color:#fff'>GEM</span></div>
</div>
<div class='wrap'>
  <div class='hero'>
    <div class='eyebrow'>Dashboard</div><h1>L1 Agent Operations</h1>
    <div style='color:#5f728d'>Monitor ticket volume, L1 resolution quality, escalation rates, and recurring issue patterns for the helpdesk team.</div>
    <div style='margin-top:8px;display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap'><span id='agent-pill' class='$agentClass'>$agentText</span><div style='display:flex;gap:8px;align-items:center'><select id='model-select'>$modelOptions</select><button class='btn2' onclick='saveModel()'>Save</button><span style='font-size:11px;color:#6c7b93'>Refreshed: <span id='lr'>-</span></span></div></div>
  </div>

  <div class='cards'>
    <div class='card'><div class='k'>Total Tickets Received</div><div class='v'>$total</div><div style='font-size:12px;color:#6c7b93'>Across all channels</div></div>
    <div class='card'><div class='k'>Module-Wise Distribution</div><div style='margin-top:10px;display:grid;gap:8px'><div style='display:flex;justify-content:space-between'><span>Environment Clearances</span><b>$high</b></div><div style='display:flex;justify-content:space-between'><span>Forest Clearances</span><b>$med</b></div><div style='display:flex;justify-content:space-between'><span>Others</span><b>$low</b></div></div></div>
    <div class='card'><div class='k'>Resolved Tickets</div><div class='v good'>$resolved</div><div style='font-size:12px;color:#6c7b93'>Successfully closed</div></div>
    <div class='card'><div class='k'>Overdue Tickets (30+ Days)</div><div class='v bad'>$overdue30</div><div style='font-size:12px;color:#6c7b93'>Pending resolution</div></div>
  </div>

  <div class='layout'>
    <div class='stack'>
      <div class='panel'>
        <h2>Level Distribution</h2>
        <div style='font-size:22px;font-weight:800;margin-bottom:12px'>Classification mix</div>
        <div style='display:grid;gap:10px'>
          <div><div style='display:flex;justify-content:space-between'><span>L1</span><b>$open</b></div><div style='height:10px;background:#e8eef4;border-radius:999px;overflow:hidden'><span style='display:block;height:100%;width:72%;background:#2c8a56'></span></div></div>
          <div><div style='display:flex;justify-content:space-between'><span>L2</span><b>$inprog</b></div><div style='height:10px;background:#e8eef4;border-radius:999px;overflow:hidden'><span style='display:block;height:100%;width:44%;background:#3a78b7'></span></div></div>
          <div><div style='display:flex;justify-content:space-between'><span>L3</span><b>$escalated</b></div><div style='height:10px;background:#e8eef4;border-radius:999px;overflow:hidden'><span style='display:block;height:100%;width:26%;background:#7d4ec7'></span></div></div>
        </div>
      </div>

      <div class='panel'>
        <h2>Trend</h2>
        <div style='font-size:22px;font-weight:800;margin-bottom:10px'>Ticket volume</div>
        <div style='height:180px;border:1px dashed #c9d8df;border-radius:14px;padding:10px;background:linear-gradient(180deg,#fbfefd,#f4f9f7)'><svg viewBox='0 0 600 160' preserveAspectRatio='none' style='width:100%;height:100%'><line x1='36' y1='16' x2='36' y2='140' stroke='#d8e2e7'/><line x1='36' y1='140' x2='580' y2='140' stroke='#d8e2e7'/><polyline fill='none' stroke='#2c8a56' stroke-width='4' points='36,118 188,92 340,66 492,82 580,92'/></svg></div>
      </div>
    </div>

    <div class='stack'>
      <div class='panel'>
        <h2>Create Ticket</h2>
        <form id='tf' onsubmit='submitTicket(event)'>
          <div class='fg'>
            <div><label>Issue Title *</label><input id='ft' type='text' required/></div>
            <div><label>Proposal ID</label><input id='fp' type='text'/></div>
            <div><label>Channel</label><select id='fc'><option value='WHATSAPP'>WhatsApp</option><option value='HELPDESK' selected>Helpdesk</option><option value='EMAIL'>Email</option><option value='API'>API</option></select></div>
            <div><label>User Type</label><select id='fu'><option value='PROJECT_PROPONENT' selected>Project Proponent</option><option value='CONSULTANT'>Consultant</option><option value='AUTHORITY'>Authority</option><option value='SEIAA'>SEIAA</option><option value='MOEFCC'>MoEFCC</option></select></div>
            <div><label>Priority</label><select id='fpr'><option value='AUTO' selected>AUTO</option><option value='CRITICAL'>CRITICAL</option><option value='HIGH'>HIGH</option><option value='MEDIUM'>MEDIUM</option><option value='LOW'>LOW</option></select></div>
            <div><label>Category</label><select id='fca'><option value='AUTO' selected>AUTO</option><option value='TECHNICAL'>Technical</option><option value='PAYMENT'>Payment</option><option value='ACCESS'>Access</option><option value='PROCESS'>Process</option><option value='DATA'>Data</option><option value='GUIDANCE'>Guidance</option></select></div>
            <div><label>Submitted By</label><input id='fsb' type='text' placeholder='Name or phone'/></div>
          </div>
          <div style='margin-top:10px'><label>Description *</label><textarea id='fd' required></textarea></div>
          <div style='margin-top:12px;display:flex;gap:8px;flex-wrap:wrap'><button class='btn' type='submit'>Submit Ticket</button><button class='btn2' type='button' onclick='document.getElementById("tf").reset()'>Clear</button></div>
        </form>
      </div>

      <div class='panel'>
        <h2>Ticket Registry</h2>
        <div class='filters'><select id='xp' onchange='applyFilter()'><option value=''>All Priorities</option><option value='CRITICAL'>CRITICAL</option><option value='HIGH'>HIGH</option><option value='MEDIUM'>MEDIUM</option><option value='LOW'>LOW</option></select><select id='xs' onchange='applyFilter()'><option value=''>All Statuses</option><option value='OPEN'>OPEN</option><option value='IN_PROGRESS'>IN_PROGRESS</option><option value='ESCALATED'>ESCALATED</option><option value='RESOLVED'>RESOLVED</option><option value='CLOSED'>CLOSED</option></select><select id='xc' onchange='applyFilter()'><option value=''>All Channels</option><option value='WHATSAPP'>WHATSAPP</option><option value='HELPDESK'>HELPDESK</option><option value='EMAIL'>EMAIL</option><option value='API'>API</option></select><input id='xq' type='text' placeholder='Search title...' oninput='applyFilter()'/></div>
        <div class='table-shell'><table><thead><tr><th>Ticket #</th><th>Channel</th><th>Title</th><th>Status</th><th>Priority</th><th>Model</th><th>Msgs</th><th>Files</th><th>Created</th></tr></thead><tbody id='tb'>$rows</tbody></table></div>
      </div>

      <div class='panel'>
        <h2>Ticket Detail and Reply</h2>
        <div class='ticket-detail' id='detail-empty'>Select a ticket to inspect conversation, attach screenshot, and reply over WhatsApp.</div>
        <div class='ticket-detail' id='detail-view' style='display:none'>
          <h3 id='detail-title'></h3>
          <div class='detail-grid'>
            <div><label>Status</label><div id='detail-status'></div></div>
            <div><label>Channel</label><div id='detail-channel'></div></div>
            <div><label>Priority</label><div id='detail-priority'></div></div>
            <div><label>Model</label><div id='detail-model'></div></div>
            <div><label>Proposal</label><div id='detail-proposal'></div></div>
            <div><label>Submitted By</label><div id='detail-sender'></div></div>
            <div><label>WhatsApp Recipient</label><div id='detail-recipient'></div></div>
            <div><label>Last Delivery Note</label><div id='detail-notes'></div></div>
          </div>
          <div style='margin-top:12px'><label>Conversation</label><div class='conversation' id='detail-conversation'></div></div>
          <div style='margin-top:12px'><label>Attachments</label><div class='attachment-preview' id='detail-attachments'></div></div>
          <div style='margin-top:12px'><label>Reply Message</label><textarea id='reply-text'></textarea></div>
          <div class='fg' style='margin-top:10px'>
            <div><label>Screenshot or file</label><input id='reply-file' type='file' accept='image/*,.pdf'/></div>
            <div><label>Delivery mode</label><select id='reply-mode'><option value='INTERNAL'>Internal note only</option><option value='WHATSAPP'>Send to WhatsApp</option></select></div>
            <div><label>Recipient phone</label><input id='reply-phone' type='text' placeholder='919876543210'/></div>
          </div>
          <div style='margin-top:12px;display:flex;gap:8px;flex-wrap:wrap'><button class='btn' onclick='submitReply()'>Save Reply</button><button class='btn2' onclick='markResolved()'>Mark Resolved</button></div>
        </div>
      </div>
    </div>
  </div>
</div>
<div id='toast'></div>
<script>
var tickets = $ticketsJson;
var settings = $settingsJson;
var selectedTicketId = null;
setInterval(function(){ location.reload(); }, 30000);
document.getElementById('lr').textContent = new Date().toLocaleTimeString();
document.getElementById('model-select').value = settings.selected_model || 'gemini-2.5-flash-lite';
updateAgentPill(settings.agent_health);

function updateAgentPill(agentHealth){ var pill=document.getElementById('agent-pill'); if(!agentHealth||!agentHealth.up){ pill.className='warn-pill'; pill.textContent='AI agent offline'; return; } pill.className='status-pill'; pill.textContent='AI agent online'; }
function findTicket(id){ for(var i=0;i<tickets.length;i++){ if(tickets[i].id===id){ return tickets[i]; } } return null; }
function esc(s){ return String(s||'').replace(/[&<>\"]/g, function(c){ return ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;'}[c]||c); }); }

function selectTicket(id){
  selectedTicketId=id;
  var t=findTicket(id); if(!t){ return; }
  document.getElementById('detail-empty').style.display='none';
  document.getElementById('detail-view').style.display='block';
  document.getElementById('detail-title').textContent=t.ticket_number+' - '+t.title;
  document.getElementById('detail-status').textContent=t.status;
  document.getElementById('detail-channel').textContent=t.channel;
  document.getElementById('detail-priority').textContent=t.priority;
  document.getElementById('detail-model').textContent=(t.metadata&&t.metadata.selected_model)?t.metadata.selected_model:(settings.selected_model||'n/a');
  document.getElementById('detail-proposal').textContent=t.proposal_id||'-';
  document.getElementById('detail-sender').textContent=t.submitted_by||'-';
  document.getElementById('detail-recipient').textContent=t.whatsapp_recipient||'-';
  document.getElementById('detail-notes').textContent=t.notes||'-';
  document.getElementById('reply-text').value='';
  document.getElementById('reply-file').value='';
  document.getElementById('reply-phone').value=t.whatsapp_recipient||'';
  document.getElementById('reply-mode').value=t.channel==='WHATSAPP'?'WHATSAPP':'INTERNAL';
  renderConversation(t); renderAttachments(t);
}

function renderConversation(t){
  var el=document.getElementById('detail-conversation');
  var list=t.messages||[];
  if(!list.length){ el.innerHTML='<div class="meta">No conversation messages captured yet.</div>'; return; }
  var h='';
  for(var i=0;i<list.length;i++){
    var m=list[i], c=(m.sender_type||'SYSTEM').toLowerCase();
    h+='<div class="bubble '+c+'"><div><strong>'+esc(m.sender_type||'SYSTEM')+'</strong> '+esc(m.content||'')+'</div><div class="meta">'+esc(m.created_at||'')+'</div></div>';
  }
  el.innerHTML=h;
}

function renderAttachments(t){
  var el=document.getElementById('detail-attachments');
  var list=t.attachments||[];
  if(!list.length){ el.innerHTML='<div class="meta">No attachments yet.</div>'; return; }
  var h='';
  for(var i=0;i<list.length;i++){
    var a=list[i]; h+='<div class="attachment-card">';
    if(a.content_base64&&a.mime_type&&a.mime_type.indexOf('image/')===0){ h+='<img src="data:'+esc(a.mime_type)+';base64,'+a.content_base64+'" alt="'+esc(a.filename||'attachment')+'"/>'; }
    h+='<div style="margin-top:6px;font-size:12px;font-weight:600">'+esc(a.filename||'attachment')+'</div><div class="meta">'+esc(a.mime_type||'')+'</div></div>';
  }
  el.innerHTML=h;
}

function submitTicket(e){
  e.preventDefault();
  var p={title:document.getElementById('ft').value,description:document.getElementById('fd').value,channel:document.getElementById('fc').value,user_type:document.getElementById('fu').value,priority:document.getElementById('fpr').value,category:document.getElementById('fca').value,proposal_id:document.getElementById('fp').value,submitted_by:document.getElementById('fsb').value};
  fetch('/api/tickets',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)}).then(function(r){return r.json();}).then(function(d){toast('Ticket '+d.ticket_number+' created | Priority: '+d.priority);setTimeout(function(){location.reload();},900);}).catch(function(){toast('Error submitting ticket',true);});
}

function saveModel(){
  var model=document.getElementById('model-select').value;
  fetch('/api/settings/model',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model_name:model})}).then(function(){toast('Model saved: '+model);setTimeout(function(){location.reload();},600);}).catch(function(){toast('Model update failed',true);});
}

function applyFilter(){
  var fp=document.getElementById('xp').value, fs=document.getElementById('xs').value, fc=document.getElementById('xc').value, fq=document.getElementById('xq').value.toLowerCase();
  var rows=document.querySelectorAll('#tb tr');
  for(var i=0;i<rows.length;i++){
    var r=rows[i];
    var show=(!fp||r.getAttribute('data-priority')===fp)&&(!fs||r.getAttribute('data-status')===fs)&&(!fc||r.getAttribute('data-channel')===fc)&&(!fq||r.textContent.toLowerCase().indexOf(fq)>=0);
    r.style.display=show?'':'none';
  }
}

function postReply(payload){
  fetch('/api/tickets/'+selectedTicketId+'/reply',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}).then(function(r){return r.json();}).then(function(d){toast(d.notes||'Reply saved');setTimeout(function(){location.reload();},800);}).catch(function(){toast('Reply failed',true);});
}

function submitReply(){
  if(!selectedTicketId){ toast('Select a ticket first',true); return; }
  var replyText=document.getElementById('reply-text').value.trim();
  if(!replyText){ toast('Reply text is required',true); return; }
  var fileInput=document.getElementById('reply-file');
  var mode=document.getElementById('reply-mode').value;
  var replyPhone=document.getElementById('reply-phone').value.trim();
  var payload={reply_text:replyText,send_mode:mode,reply_phone:replyPhone,attachments:[]};
  if(fileInput.files&&fileInput.files.length>0){
    var f=fileInput.files[0], reader=new FileReader();
    reader.onload=function(){ var dataUrl=reader.result||''; var base64=dataUrl.indexOf(',')>=0?dataUrl.split(',')[1]:''; payload.attachments=[{file_name:f.name,mime_type:f.type||'application/octet-stream',content_base64:base64}]; postReply(payload); };
    reader.readAsDataURL(f);
  } else { postReply(payload); }
}

function markResolved(){ if(!selectedTicketId){ toast('Select a ticket first',true); return; } fetch('/api/tickets/'+selectedTicketId+'/status',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({status:'RESOLVED'})}).then(function(){toast('Status updated to RESOLVED');setTimeout(function(){location.reload();},700);}); }
function toast(msg,err){ var t=document.getElementById('toast'); t.textContent=msg; t.style.background=err?'#b42318':'#1d6f42'; t.style.display='block'; setTimeout(function(){t.style.display='none';},3000); }
if(tickets.length){ selectTicket(tickets[0].id); }
</script></body></html>
"@
}

function Send-Response($ctx, [int]$code, [string]$body, [string]$mime = "text/html") {
  $bytes = [System.Text.Encoding]::UTF8.GetBytes($body)
  $resp = $ctx.Response

  try {
    $resp.StatusCode = $code
    $resp.ContentType = "$mime; charset=utf-8"
    $resp.ContentLength64 = $bytes.Length
    $resp.OutputStream.Write($bytes, 0, $bytes.Length)
  } catch {
    return
  } finally {
    try {
      $resp.OutputStream.Close()
    } catch {
    }
  }
}

function Send-Json($ctx, [int]$code, $obj) { Send-Response $ctx $code ($obj | ConvertTo-Json -Depth 20) "application/json" }

function Read-Body($ctx) {
  $reader = New-Object System.IO.StreamReader($ctx.Request.InputStream, [System.Text.Encoding]::UTF8)
  $reader.ReadToEnd()
}

$store = Load-Store
$store = Seed-Data $store

$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://localhost:$Port/")
$listener.Start()

Write-Host ""
Write-Host "=================================================="
Write-Host "  PARIVESH Ticket Dashboard"
Write-Host "  Open:    http://localhost:$Port"
Write-Host "  API POST http://localhost:$Port/api/tickets"
Write-Host "  Tickets: $(@($store.tickets).Count)"
Write-Host "  Ctrl+C to stop"
Write-Host "=================================================="
Write-Host ""

try {
  while ($listener.IsListening) {
    $ctx = $listener.GetContext()
    $path = $ctx.Request.Url.AbsolutePath.TrimEnd("/")
    $method = $ctx.Request.HttpMethod.ToUpper()

    try {
      if ([string]::IsNullOrWhiteSpace($path)) { $path = "/" }

      if ($method -eq "GET" -and $path -eq "/") {
        Send-Response $ctx 200 (Build-DashboardHtml (Load-Store)) "text/html"
      }
      elseif ($method -eq "GET" -and $path -eq "/api/tickets") {
        Send-Json $ctx 200 @((Load-Store).tickets)
      }
      elseif ($method -eq "GET" -and $path -match "^/api/tickets/([^/]+)$") {
        $id = $Matches[1]
        $ticket = @((Load-Store).tickets | Where-Object { $_.id -eq $id }) | Select-Object -First 1
        if ($null -eq $ticket) { Send-Json $ctx 404 @{ error = "Ticket not found" } }
        else { Send-Json $ctx 200 $ticket }
      }
      elseif ($method -eq "POST" -and $path -eq "/api/tickets") {
        $body = Read-Body $ctx | ConvertFrom-Json
        $s = Load-Store
        $t = New-Ticket -store $s -title (Coalesce $body.title "Untitled Issue") -description (Coalesce $body.description "") -channel (Coalesce $body.channel "API") -userType (Coalesce $body.user_type "PROJECT_PROPONENT") -proposalId (Coalesce $body.proposal_id "") -priority (Coalesce $body.priority "AUTO") -category (Coalesce $body.category "AUTO") -submittedBy (Coalesce $body.submitted_by "")
        Send-Json $ctx 201 $t
      }
      elseif ($method -eq "POST" -and $path -match "^/api/tickets/([^/]+)/reply$") {
        $id = $Matches[1]
        $body = Read-Body $ctx | ConvertFrom-Json
        $att = @()
        if ($null -ne $body.attachments) {
          foreach ($a in @($body.attachments)) {
            $att += [pscustomobject]@{ file_name = (Coalesce $a.file_name "attachment"); mime_type = (Coalesce $a.mime_type "application/octet-stream"); content_base64 = (Coalesce $a.content_base64 "") }
          }
        }
        $t = Add-TicketReply -store (Load-Store) -id $id -replyText (Coalesce $body.reply_text "") -sendMode (Coalesce $body.send_mode "INTERNAL") -replyPhone (Coalesce $body.reply_phone "") -attachments $att
        if ($null -eq $t) { Send-Json $ctx 404 @{ error = "Ticket not found" } }
        else { Send-Json $ctx 200 $t }
      }
      elseif ($method -eq "POST" -and $path -match "^/api/tickets/([^/]+)/status$") {
        $id = $Matches[1]
        $body = Read-Body $ctx | ConvertFrom-Json
        $status = (Coalesce $body.status "OPEN").ToUpper()
        $allowed = @("OPEN","IN_PROGRESS","ESCALATED","RESOLVED","CLOSED")
        if ($allowed -notcontains $status) { Send-Json $ctx 400 @{ error = "Invalid status" } }
        else {
          $t = Update-TicketStatus -store (Load-Store) -id $id -status $status
          if ($null -eq $t) { Send-Json $ctx 404 @{ error = "Ticket not found" } }
          else { Send-Json $ctx 200 $t }
        }
      }
      elseif ($method -eq "GET" -and $path -eq "/api/settings/model") {
        $s = Load-Store
        Send-Json $ctx 200 @{ model_name = $s.settings.selected_model; updated_at = (Get-Date).ToString("o") }
      }
      elseif ($method -eq "POST" -and $path -eq "/api/settings/model") {
        $body = Read-Body $ctx | ConvertFrom-Json
        $name = Coalesce $body.model_name "gemini-2.5-flash-lite"
        $s = Load-Store
        $s.settings.selected_model = $name
        Save-Store $s
        Send-Json $ctx 200 @{ model_name = $name; updated_at = (Get-Date).ToString("o") }
      }
      elseif ($method -eq "GET" -and $path -eq "/api/agent/status") {
        $h = Get-AgentHealth
        $s = Load-Store
        $s.settings.agent_health = $h
        Save-Store $s
        Send-Json $ctx 200 $h
      }
      else {
        Send-Json $ctx 404 @{ error = "Route not found"; path = $path; method = $method }
      }
    } catch {
      Send-Json $ctx 500 @{ error = $_.Exception.Message }
    }
  }
} finally {
  $listener.Stop()
  $listener.Close()
}

