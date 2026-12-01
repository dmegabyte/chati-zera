# Заполняет локальный конфиг из шаблона. Запускать из клона репозитория.
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Split-Path -Parent $PSScriptRoot)).Path
$cfg = $root -replace '\\', '/'

$created = $false
if (-not (Test-Path "$root\opencode.jsonc")) {
  $text = (Get-Content "$root\templates\opencode.windows.jsonc" -Raw).
    Replace('{{CONFIG_DIR}}', $cfg).
    Replace('{{HOME_WIN}}', $env:USERPROFILE)
  [IO.File]::WriteAllText("$root\opencode.jsonc", $text, [Text.UTF8Encoding]::new($false))
  Write-Host "created: opencode.jsonc"
  $created = $true
} else {
  Write-Host "skip: opencode.jsonc already exists"
}

if (-not (Test-Path "$root\AGENTS.local.md")) {
  $local = (Get-Content "$root\templates\AGENTS.local.windows.md" -Raw).
    Replace('<user>', $env:USERNAME)
  [IO.File]::WriteAllText("$root\AGENTS.local.md", $local, [Text.UTF8Encoding]::new($false))
  Write-Host "created: AGENTS.local.md"
} else {
  Write-Host "skip: AGENTS.local.md already exists"
}

if (-not (Select-String -Path "$root\opencode.jsonc" -Pattern '^\s*"model"\s*:' -Quiet)) {
  Write-Host ""
  Write-Host "Модель не задана. Посмотрите доступные: opencode models"
  Write-Host "Затем добавьте строку model в opencode.jsonc или выберите модель в TUI через /model."
}

if ($created) {
  $py = Get-Command python -ErrorAction SilentlyContinue
  if (-not $py) { $py = Get-Command python3 -ErrorAction SilentlyContinue }
  if ($py) {
    & $py.Source "$root\scripts\profile.py" chati zera
    Write-Host "antigravity-focus: не выбран. Поставить: python scripts/profile.py focus zera"
  } else {
    Write-Host "Дальше: python scripts/profile.py chati zera   # или: focus zera"
  }
}

Write-Host "Next:"
Write-Host "  opencode auth login"
Write-Host "  opencode debug agents   # роли выбранных сущностей"
Write-Host "  opencode run `"Reply with OK`""
