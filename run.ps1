param([int]$Port = 8765)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$interpreters = @(
    (Join-Path $PSScriptRoot '.venv/Scripts/python.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs/Python/Python312/python.exe')
)
foreach ($candidate in $interpreters) {
    if (Test-Path -LiteralPath $candidate) {
        & $candidate app.py --port $Port
        exit $LASTEXITCODE
    }
}
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 app.py --port $Port
} else {
    & python app.py --port $Port
}
exit $LASTEXITCODE
