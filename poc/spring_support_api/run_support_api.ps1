param(
    [string]$JavaHome = "C:\Program Files\Eclipse Adoptium\jdk-17.0.19.10-hotspot",
    [string]$ServerPort = "18084",
    [string]$AiAgentBaseUrl = "http://localhost:8100",
    [string]$VerifyToken = "my_verify_token",
    [switch]$StopExistingListener = $true
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not (Test-Path $JavaHome)) {
    throw "JAVA_HOME path not found: $JavaHome"
}

$env:JAVA_HOME = $JavaHome
if (-not ($env:Path -split ';' | Where-Object { $_ -eq "$JavaHome\bin" })) {
    $env:Path = "$JavaHome\bin;" + $env:Path
}

# Use Windows certificate store to avoid stale JDK truststore issues for Graph API calls.
if ([string]::IsNullOrWhiteSpace($env:JAVA_TOOL_OPTIONS)) {
    $env:JAVA_TOOL_OPTIONS = "-Djavax.net.ssl.trustStoreType=WINDOWS-ROOT"
} elseif ($env:JAVA_TOOL_OPTIONS -notmatch "trustStoreType=WINDOWS-ROOT") {
    $env:JAVA_TOOL_OPTIONS = "$env:JAVA_TOOL_OPTIONS -Djavax.net.ssl.trustStoreType=WINDOWS-ROOT"
}

$env:SERVER_PORT = $ServerPort
$env:AI_AGENT_BASE_URL = $AiAgentBaseUrl
$env:WHATSAPP_WEBHOOK_VERIFY_TOKEN = $VerifyToken

if ($StopExistingListener) {
    $procId = Get-NetTCPConnection -LocalPort ([int]$ServerPort) -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1 -ExpandProperty OwningProcess
    if ($procId) {
        Stop-Process -Id $procId -Force
        Write-Host "Stopped process $procId on port $ServerPort"
    }
}

if ([string]::IsNullOrWhiteSpace($env:WHATSAPP_ACCESS_TOKEN)) {
    Write-Warning "WHATSAPP_ACCESS_TOKEN is not set in this shell. Outbound WhatsApp sends will fail."
}
if ([string]::IsNullOrWhiteSpace($env:WHATSAPP_PHONE_NUMBER_ID)) {
    Write-Warning "WHATSAPP_PHONE_NUMBER_ID is not set in this shell. Outbound WhatsApp sends will fail."
}

Set-Location $scriptDir

Write-Host "Starting support API with Java:" -ForegroundColor Cyan
java -version

mvn -DskipTests spring-boot:run