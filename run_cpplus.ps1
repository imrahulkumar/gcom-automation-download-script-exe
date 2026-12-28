param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ScriptArgs
)

$pythonPath = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$scriptPath = Join-Path $PSScriptRoot "cpplus_login.py"

if (-not (Test-Path -LiteralPath $pythonPath)) {
    Write-Error "Project Python was not found at $pythonPath. Create the environment with: py -m venv .venv"
    exit 1
}

& $pythonPath $scriptPath @ScriptArgs
exit $LASTEXITCODE
