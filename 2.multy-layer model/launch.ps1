param([ValidateSet('kobe','waves')][string]$Mode = 'kobe')
$ErrorActionPreference = 'Stop'
$taskPythonCandidates = @(
    "$env:USERPROFILE\miniconda3\python.exe",
    "$env:USERPROFILE\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
)
foreach ($taskCommand in @('python','python3','py')) {
    $taskFound = Get-Command $taskCommand -ErrorAction SilentlyContinue
    if ($taskFound) { $taskPythonCandidates += $taskFound.Source }
}
$taskInterpreter = $null
foreach ($taskCandidate in $taskPythonCandidates | Select-Object -Unique) {
    if (-not (Test-Path -LiteralPath $taskCandidate)) { continue }
    try {
        & $taskCandidate -c 'import numpy, matplotlib' 2>$null
        if ($LASTEXITCODE -eq 0) { $taskInterpreter = $taskCandidate; break }
    } catch { continue }
}
if (-not $taskInterpreter) { throw 'Python with numpy and matplotlib is required. See README.md.' }
$taskArguments = @('--open')
if ($Mode -eq 'waves') {
    $taskPga = Read-Host 'Target PGA in gal (Enter = 510)'
    if ([string]::IsNullOrWhiteSpace($taskPga)) { $taskPga = '510' }
    $taskArguments += @('--gal', $taskPga)
}
$env:PYTHONIOENCODING = 'utf-8'
& $taskInterpreter (Join-Path $PSScriptRoot "PY\run_$Mode.py") @taskArguments
if ($LASTEXITCODE -eq 1) { Write-Host 'See the visual report for stopped cases or errors.' }
