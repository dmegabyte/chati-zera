#!/usr/bin/env bash
# Заполняет локальный конфиг из шаблона. Запускать из клона репозитория.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

created=0
if [ ! -f "$root/opencode.jsonc" ]; then
  sed -e "s|{{CONFIG_DIR}}|$root|g" -e "s|{{HOME}}|$HOME|g" \
    "$root/templates/opencode.wsl.jsonc" > "$root/opencode.jsonc"
  echo "created: opencode.jsonc"
  created=1
else
  echo "skip: opencode.jsonc already exists"
fi

if [ ! -f "$root/AGENTS.local.md" ]; then
  cp "$root/templates/AGENTS.local.wsl.md" "$root/AGENTS.local.md"
  echo "created: AGENTS.local.md"
else
  echo "skip: AGENTS.local.md already exists"
fi

if ! grep -q '^[[:space:]]*"model"' "$root/opencode.jsonc"; then
  echo
  echo "Модель не задана. Посмотрите доступные: opencode models"
  echo "Затем добавьте \"model\" в opencode.jsonc или выберите модель в TUI через /model."
fi

if [ "$created" = "1" ] && command -v python3 >/dev/null 2>&1; then
  # свежий клон: собираем согласованный состав, а не «всё сразу»
  python3 "$root/scripts/profile.py" chati zera
  echo "antigravity-focus: не выбран. Поставить: python3 scripts/profile.py focus zera"
fi

cat <<TXT

Next:
  opencode auth login
  opencode debug agents     # роли выбранных сущностей
  opencode run "Reply with OK"
TXT
