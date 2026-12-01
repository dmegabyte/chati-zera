#!/usr/bin/env sh
# Установка chati-zera в конфиг OpenCode одной командой.
#
#   curl -fsSL https://raw.githubusercontent.com/dmegabyte/chati-zera/main/install.sh | sh
#   sh install.sh --focus --zera
#
# Три сущности включаются независимо: chati, zera, focus.
# Без флагов ставит chati + zera.
set -eu

REPO="https://github.com/dmegabyte/chati-zera.git"
TARGET="${CONFIG_DIR:-$HOME/.config/opencode}"
MODEL=""
ENTITIES=""

usage() {
  cat <<'TXT'
Установка chati-zera: три независимые сущности.

  --chati        ЧАТИ и executor: правила, координатор, исполнитель
  --zera         принцип ZERA, кардинальное правило и скилл zera-cleanup
  --focus        Antigravity Focus: плагин, 7 инструментов, 5 ролей (OpenCode 2.x)

  --dir PATH     куда ставить (по умолчанию ~/.config/opencode)
  --model NAME   прописать модель, например openai/gpt-5
  --mode MODE    старое имя набора: chati | zera | both
  -h, --help     эта справка

Без флагов ставит chati + zera. zera сочетается с любой сущностью;
chati и focus — разные основные агенты, вместе не включаются.
TXT
}

while [ $# -gt 0 ]; do
  case "$1" in
    --chati) ENTITIES="$ENTITIES chati"; shift ;;
    --zera) ENTITIES="$ENTITIES zera"; shift ;;
    --focus) ENTITIES="$ENTITIES focus"; shift ;;
    --dir) TARGET="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    --mode)
      case "$2" in
        chati) ENTITIES="$ENTITIES chati" ;;
        zera) ENTITIES="$ENTITIES zera" ;;
        both) ENTITIES="$ENTITIES chati zera" ;;
        *) echo "Режим должен быть chati, zera или both." >&2; exit 2 ;;
      esac
      shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Неизвестный параметр: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[ -n "$ENTITIES" ] || ENTITIES=" chati zera"

case " $ENTITIES " in
  *" chati "*)
    case " $ENTITIES " in
      *" focus "*)
        echo "chati и focus — разные основные агенты: выберите один." >&2
        echo "  --chati --zera        или        --focus --zera" >&2
        exit 2 ;;
    esac ;;
esac

if [ -f "$TARGET" ]; then
  echo "$TARGET — это файл, а не каталог." >&2
  exit 1
fi

if [ -d "$TARGET/.git" ]; then
  url="$(git -C "$TARGET" remote get-url origin 2>/dev/null || true)"
  case "$url" in
    *chati-zera*)
      echo "Уже установлено: $TARGET"
      echo "Обновление: cd $TARGET && git pull && python3 scripts/profile.py$ENTITIES"
      ;;
    *)
      echo "В $TARGET уже другой git-репозиторий ($url)." >&2
      echo "Укажите другой каталог: --dir PATH" >&2
      exit 1
      ;;
  esac
elif [ -e "$TARGET" ] && [ -n "$(ls -A "$TARGET" 2>/dev/null || true)" ]; then
  echo "Каталог $TARGET не пуст и это не chati-zera." >&2
  echo "Укажите другой каталог: --dir PATH" >&2
  exit 1
else
  echo "Клонирую в $TARGET"
  mkdir -p "$(dirname "$TARGET")"
  git clone "$REPO" "$TARGET"
fi

bash "$TARGET/scripts/bootstrap.sh"

if [ -n "$MODEL" ]; then
  sed -i "s|^\([[:space:]]*\)// \"model\": \"<provider>/<model>\",|\1\"model\": \"$MODEL\",|" "$TARGET/opencode.jsonc"
  if grep -q "\"model\": \"$MODEL\"" "$TARGET/opencode.jsonc"; then
    echo "Модель: $MODEL"
  else
    echo "Не смог прописать модель — добавьте вручную в $TARGET/opencode.jsonc" >&2
  fi
fi

if command -v python3 >/dev/null 2>&1; then
  # shellcheck disable=SC2086  # список сущностей передаётся позиционными аргументами
  python3 "$TARGET/scripts/profile.py" $ENTITIES
else
  echo "python3 не найден: сущности не применены." >&2
  echo "  python3 $TARGET/scripts/profile.py$ENTITIES" >&2
fi

if ! command -v opencode >/dev/null 2>&1; then
  echo
  echo "OpenCode не найден. Установите: https://opencode.ai/docs"
fi

cat <<TXT

Готово. Дальше:
  opencode auth login
  opencode            # выберите модель в TUI через /model, если не задали
TXT
