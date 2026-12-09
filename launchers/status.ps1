# ============================================================
#  AIGC Comic Pipeline - service status (HTTP level check)
# ============================================================
$targets = @(
    @{ Name = 'media-gateway'; Port = 8001; Url = 'http://localhost:8001/health' },
    @{ Name = 'agent-runtime'; Port = 8002; Url = 'http://localhost:8002/health' },
    @{ Name = 'control-plane'; Port = 8080; Url = 'http://localhost:8080/api/projects' },
    @{ Name = 'frontend';      Port = 5173; Url = 'http://localhost:5173/' }
)

Write-Host ''
Write-Host '=== services ==='
foreach ($t in $targets) {
    try {
        $null = Invoke-WebRequest -Uri $t.Url -TimeoutSec 3 -UseBasicParsing
        Write-Host ("  {0,-16} :{1}  [ UP ]" -f $t.Name, $t.Port) -ForegroundColor Green
    } catch {
        Write-Host ("  {0,-16} :{1}  [ DOWN ]" -f $t.Name, $t.Port) -ForegroundColor Red
    }
}
Write-Host ''
Write-Host '=== endpoints ==='
Write-Host '  frontend       http://localhost:5173'
Write-Host '  control-plane  http://localhost:8080/api/projects'
Write-Host '  agent-runtime  http://localhost:8002/health'
Write-Host '  media-gateway  http://localhost:8001/health'
Write-Host ''
