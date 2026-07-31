$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    $python = 'python'
}

Push-Location $root
& $python -m hierarchical_supervisor_agent run 'Design a customer support triage workflow with escalation and approval gates.' --json-output
& $python -m hierarchical_supervisor_agent run 'Urgently deploy an external workflow immediately.' --json-output
& $python -m hierarchical_supervisor_agent run 'Plan an audit workflow and export the plan.' --auto-approve --json-output
Pop-Location
