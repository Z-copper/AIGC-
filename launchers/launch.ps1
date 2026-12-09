# ============================================================
#  AIGC Comic Pipeline - launcher (called by start-all.bat)
#  Starts the three services in their own windows, then waits
#  until each HTTP endpoint answers before reporting status.
# ============================================================
$ErrorActionPreference = 'Continue'
$here = $PSScriptRoot
$root = Split-Path $here -Parent

$jar = Join-Path $root 'backend\java\target\control-plane-0.1.0.jar'
if (-not (Test-Path $jar)) {
    Write-Host '[build] control-plane jar missing, packaging (about 1 min)...' -ForegroundColor Yellow
    Push-Location (Join-Path $root 'backend\java')
    & cmd /c 'mvnw.cmd -B package -DskipTests'
    Pop-Location
}

Write-Host '[1/3] agent-runtime  :8002'
Start-Process -FilePath (Join-Path $here 'svc-agent.bat') -WindowStyle Minimized
Start-Sleep -Seconds 4

Write-Host '[2/3] control-plane  :8080'
Start-Process -FilePath (Join-Path $here 'svc-control.bat') -WindowStyle Minimized
Start-Sleep -Seconds 2

Write-Host '[3/3] frontend       :5173'
Start-Process -FilePath (Join-Path $here 'svc-frontend.bat') -WindowStyle Minimized

$targets = @(
    @{ Name = 'agent-runtime'; Url = 'http://localhost:8002/health' },
    @{ Name = 'control-plane'; Url = 'http://localhost:8080/api/projects' },
    @{ Name = 'frontend';      Url = 'http://localhost:5173/' }
)

Write-Host ''
Write-Host 'Waiting for services to answer...'
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 2
    $down = 0
    foreach ($t in $targets) {
        try { $null = Invoke-WebRequest -Uri $t.Url -TimeoutSec 2 -UseBasicParsing } catch { $down++ }
    }
    if ($down -eq 0) { break }
}

Write-Host ''
Write-Host '=== status ==='
foreach ($t in $targets) {
    try {
        $null = Invoke-WebRequest -Uri $t.Url -TimeoutSec 3 -UseBasicParsing
        Write-Host ("  {0,-16} {1}  [ UP ]" -f $t.Name, $t.Url) -ForegroundColor Green
    } catch {
        Write-Host ("  {0,-16} {1}  [ DOWN ]" -f $t.Name, $t.Url) -ForegroundColor Red
    }
}
Write-Host ''
Write-Host 'Open  http://localhost:5173  in your browser.'
Write-Host 'Each service runs in its own window - close a window to stop it.'
Write-Host 'Use stop-all.bat to stop everything at once.'
Write-Host ''
