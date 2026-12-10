$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$TargetDir = Join-Path $HOME ".gemini\config\plugins\agy-companion"

Write-Host "Installing Agy Companion plugin to $TargetDir ..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null

$Items = @("plugin.json", "mcp_config.json", "hooks.json", "README.md", "LICENSE", "assets", "dist", "rules", "skills")
foreach ($Item in $Items) {
    $Src = Join-Path $RepoRoot $Item
    $Dst = Join-Path $TargetDir $Item
    if (Test-Path $Src) {
        if (Test-Path $Dst) { Remove-Item -Recurse -Force $Dst }
        Copy-Item -Recurse -Force $Src $Dst
    }
}

$ServerSrc = Join-Path $RepoRoot "server"
$ServerDst = Join-Path $TargetDir "server"
New-Item -ItemType Directory -Force -Path $ServerDst | Out-Null
Get-ChildItem -Path $ServerSrc -File | ForEach-Object {
    Copy-Item -Force $_.FullName (Join-Path $ServerDst $_.Name)
}

if (Get-Command uv -ErrorAction SilentlyContinue) {
    Write-Host "Pre-syncing Python MCP server dependencies with uv..." -ForegroundColor Cyan
    Push-Location $ServerDst
    uv sync
    Pop-Location
} else {
    Write-Warning "uv was not found in PATH. Install uv (https://docs.astral.sh/uv/) so the MCP server can start automatically."
}

Write-Host "Installed! Open Antigravity and say: 'Open my Agy Companion pet and RGB studio'" -ForegroundColor Green
