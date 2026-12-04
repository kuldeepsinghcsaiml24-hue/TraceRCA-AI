
param(
    [Parameter(Mandatory = $true)]
    [guid]$ApprovalId,

    [Parameter(Mandatory = $true)]
    [string]$Token
)

$ErrorActionPreference = "Stop"

$baseUrl = "http://127.0.0.1:8000"

$headers = @{
    Authorization = "Bearer $Token"
    "Content-Type" = "application/json"
}

Write-Host "[1/4] Checking approval..." -ForegroundColor Cyan

$approval = Invoke-RestMethod `
    -Uri "$baseUrl/remediation/approvals/$ApprovalId" `
    -Headers $headers

if ($approval.status -ne "APPROVED") {
    throw "Human approval is required."
}

if ([datetimeoffset]::Parse($approval.expires_at) -le
    [datetimeoffset]::UtcNow) {
    throw "Approval has expired."
}

if ($approval.execution_status -ne "NOT_EXECUTED" -or
    $approval.execution_authorized -ne $false) {
    throw "Approval has already entered execution."
}

Write-Host "[2/4] Creating execution..." -ForegroundColor Cyan

$body = @{
    approval_id = $ApprovalId.ToString()
    idempotency_key = [guid]::NewGuid().ToString()
} | ConvertTo-Json

$execution = Invoke-RestMethod `
    -Uri "$baseUrl/remediation/executions" `
    -Method Post `
    -Headers $headers `
    -Body $body

if ($execution.status -ne "PENDING") {
    throw "Execution creation failed."
}

$executionId = $execution.execution_id

Write-Host "Execution ID: $executionId"

Write-Host "[3/4] Authorizing..." -ForegroundColor Cyan

$authorized = Invoke-RestMethod `
    -Uri "$baseUrl/remediation/executions/$executionId/authorize" `
    -Method Post `
    -Headers $headers

if ($authorized.status -ne "AUTHORIZED") {
    throw "Execution authorization failed."
}

Write-Host "[4/4] Executing recovery..." -ForegroundColor Cyan

$result = Invoke-RestMethod `
    -Uri "$baseUrl/remediation/executions/$executionId/execute" `
    -Method Post `
    -Headers $headers `
    -TimeoutSec 120

$result | ConvertTo-Json -Depth 15

if ($result.status -ne "SUCCEEDED") {
    throw "Recovery did not succeed. Inspect execution record."
}

Write-Host "RECOVERY SUCCEEDED" -ForegroundColor Green
Write-Host "Formal telemetry verification remains required."
