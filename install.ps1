# Установка chati-zera в конфиг OpenCode одной командой.
#
#   irm https://raw.githubusercontent.com/dmegabyte/chati-zera/main/install.ps1 | iex
#   .\install.ps1 -Focus -Zera
#
# Три сущности включаются независимо: chati, zera, focus.
# Без флагов ставит chati + zera.
param(
  [string]$Dir = "$env:USERPROFILE\.config\opencode",
  [switch]$Chati,
  [switch]$Zera,
  [switch]$Focus,
  [ValidateSet("chati", "zera", "both")][string]$Mode,
  [string]$Model
)

$ErrorActionPreference = "Stop"
$Repo = "https://github.com/dmegabyte/chati-zera.git"

$entities = @()
if ($Chati) { $entities += "chati" }
if ($Zera) { $entities += "zera" }
if ($Focus) { $entities += "focus" }
if ($Mode) {
  switch ($Mode) {
    "chati" { $entities += "chati" }
    "zera" { $entities += "zera" }
    "both" { $entities += @("chati", "zera") }
  }
}
if (-not $entities) { $entities = @("chati", "zera") }
$entities = $entities | Select-Object -Unique

if (($entities -contains "chati") -and ($entities -contains "focus")) {
  throw "chati и focus — разные основные агенты: выберите один. Используйте -Chati -Zera или -Focus -Zera."
}

if (Test-Path $Dir -PathType Leaf) {
  throw "$Dir — это файл, а не каталог."
}

if (Test-Path "$Dir\.git") {
  $url = git -C $Dir remote get-url origin
  if ($url -notmatch "chati-zera") {
    throw "В $Dir уже другой git-репозиторий ($url). Укажите другой каталог: -Dir PATH"
  }
  Write-Host "Уже установлено: $Dir"
  Write-Host "Обновление: cd $Dir; git pull; python scripts/profile.py $($entities -join ' ')"
} elseif ((Test-Path $Dir) -and ((Get-ChildItem $Dir -Force | Measure-Object).Count -gt 0)) {
  throw "Каталог $Dir не пуст и это не chati-zera. Укажите другой: -Dir PATH"
} else {
  Write-Host "Клонирую в $Dir"
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Dir) | Out-Null
  git clone $Repo $Dir
}

& "$Dir\scripts\bootstrap.ps1"

if ($Model) {
  $path = "$Dir\opencode.jsonc"
  $text = Get-Content $path -Raw
  $new = $text -replace '(?m)^\s*// "model": "<provider>/<model>",', "  `"model`": `"$Model`","
  [IO.File]::WriteAllText($path, $new, [Text.UTF8Encoding]::new($false))
  if ($new -match [regex]::Escape("`"model`": `"$Model`"")) {
    Write-Host "Модель: $Model"
  } else {
    Write-Warning "Не смог прописать модель — добавьте вручную в $path"
  }
}

$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python3 -ErrorAction SilentlyContinue }
if ($py) {
  & $py.Source "$Dir\scripts\profile.py" @entities
} else {
  Write-Warning "python не найден: сущности не применены."
  Write-Host "  python $Dir\scripts\profile.py $($entities -join ' ')"
}

if (-not (Get-Command opencode -ErrorAction SilentlyContinue)) {
  Write-Host ""
  Write-Host "OpenCode не найден. Установите: https://opencode.ai/docs"
}

Write-Host ""
Write-Host "Готово. Дальше:"
Write-Host "  opencode auth login"
Write-Host "  opencode            # выберите модель в TUI через /model, если не задали"
