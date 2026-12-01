# Три сущности: chati, zera, focus

Репозиторий собирает конфиг из трёх независимых сущностей. Каждая отвечает за своё
и подключается отдельно.

| Сущность | Что это | Файлы |
|---|---|---|
| `chati` | агентная персона: правила, координатор `ЧАТИ`, исполнитель `executor` | `AGENTS.md`, `agents/chati.md`, `agents/executor.md` |
| `zera` | принцип нулевой энтропии, кардинальное правило и уборка структуры | `ZERA.md`, `core-rules.md`, `skills/zera-cleanup` |
| `focus` | инструменты фокуса: плагин с семью инструментами и пять ролей | `plugins/antigravity-focus/`, `agents/antigravity-focus.md`, `agents/{evidence-scout,code-reviewer,coder,deep-research}.md` |

## Что с чем сочетается

`zera` — принцип, а не агент. Поэтому он сочетается с любой сущностью и работает сам по себе.
`chati` и `focus` — два разных основных агента, поэтому вместе не включаются.

| Набор | Команда | Агент по умолчанию |
|---|---|---|
| chati + zera (по умолчанию) | `scripts/profile.py chati zera` | `chati` |
| chati | `scripts/profile.py chati` | `chati` |
| zera | `scripts/profile.py zera` | встроенный OpenCode |
| focus + zera | `scripts/profile.py focus zera` | `antigravity-focus` |
| focus | `scripts/profile.py focus` | `antigravity-focus` |
| ~~chati + focus~~ | отклоняется с кодом 2 | — |

## Что меняется в конфиге

Скрипт `scripts/profile.py` собирает три блока `opencode.jsonc` из выбранного набора.
Остальное — модель, MCP, права — не трогает.

| Набор | `instructions` | `default_agent` | `plugins` |
|---|---|---|---|
| chati + zera | `style.md`, `ZERA.md`, `AGENTS.local.md` | `chati` | ключа нет |
| chati | `style.md`, `AGENTS.local.md` | `chati` | ключа нет |
| zera | `style.md`, `core-rules.md`, `ZERA.md`, `AGENTS.local.md` | ключа нет | ключа нет |
| focus + zera | `style.md`, `core-rules.md`, `ZERA.md`, `AGENTS.local.md` | `antigravity-focus` | путь к плагину |
| focus | `style.md`, `AGENTS.local.md` | `antigravity-focus` | путь к плагину |

`style.md` — общий слой, а не сущность: он подключается всегда и действует для любого
агента, включая субагентов. Это стиль ответа и порядок решения задач, а не набор ролей.

`core-rules.md` появляется только когда `chati` выключен: в `AGENTS.md` правило
«без источника нет факта» уже есть, а без конституции его нужно продублировать.

## Где живут правила фокуса

Правила `focus` — не в `instructions`, а в теле `agents/antigravity-focus.md`
(строки после frontmatter): протокол планирования, экономное чтение, контрольные
точки, сдача результата. Это системный промпт агента.

Так они не протекают в другие роли: четыре субагента фокуса получают свои тела,
а `instructions` с глобальными файлами остаётся общим слоем. При одном `focus`
в `instructions` есть только `AGENTS.local.md`.

`plugins` в конфиге — не единственный вход: OpenCode подхватывает каталог `plugins/` сам.
Поэтому выключенная сущность `focus` уводит этот каталог в `plugins.off/`.

`AGENTS.md` OpenCode читает сам из каталога конфига, поэтому при выключенном `chati`
файл переименовывается. То же происходит с файлами ролей и каталогом скилла:
выключенная сущность получает суффикс `.off`, содержимое не удаляется.

## Частичной установки нет

Сущность ставится и снимается целиком: `focus` — это каталог `plugins/` вместе с пятью
ролями и правилами внутри них, `chati` — конституция, стиль и две роли, `zera` — принцип,
кардинальное правило и скилл. Поставить плагин без правил или правила без плагина
скрипт не даст.

Перед изменениями набор проверяется: если файла не хватает, команда завершается с кодом 1
и ничего не трогает.

```sh
python3 scripts/profile.py --status
# chati: выключен
# zera: включён
# focus: включён
# агент по умолчанию: antigravity-focus
```

`НЕПОЛНЫЙ` в выводе значит, что файлы сущности разъехались (ручное копирование, обрыв
установки). Лечится возвратом файлов:

```sh
python3 scripts/profile.py --restore
python3 scripts/profile.py focus zera
```

## Команды

```sh
python3 scripts/profile.py focus zera    # собрать конфиг под выбранный набор
python3 scripts/profile.py --status      # что включено сейчас
python3 scripts/profile.py --restore     # вернуть все файлы на место
python3 scripts/profile.py --help        # краткая справка
```

Команда идемпотентна: повторный запуск с тем же набором не меняет ни файлы, ни конфиг.
Набор записывается в `.profile`.

Установщик делает то же самое сразу после клонирования:

```sh
sh install.sh --focus --zera
.\install.ps1 -Focus -Zera
```

Старые имена наборов сохранены: `--mode chati`, `--mode zera`, `--mode both`
(`both` = `chati` + `zera`).

## Обновление репозитория

Перед `git pull` верните файлы на место: переименованные в `.off` файлы для git
выглядят как удалённые, и pull может споткнуться.

```sh
cd ~/.config/opencode
python3 scripts/profile.py --restore
git pull
python3 scripts/profile.py focus zera   # вернуть свой набор
```

## Проверка

```sh
python3 scripts/profile.py --status
opencode debug agents                  # роли выбранной сущности
ls *.off agents/*.off skills/*.off 2>/dev/null   # что выключено
```

## Ограничения

- `focus` требует OpenCode 2.x: плагин использует `ctx.tool.transform`, `ctx.session.hook`
  и `ctx.storage`. На 1.18 сущность не включайте.
- Скилл `zera-cleanup` подключается только вместе с `zera`.
