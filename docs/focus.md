# Инструменты фокуса

Слой, который держит цель и текущий шаг в состоянии сессии: не даёт агенту
объявить шаг готовым без подтверждения и замечает застревание.

Каталог: `plugins/antigravity-focus/` — плагин OpenCode без зависимостей.
Роль: `agents/antigravity-focus.md`.

## Инструменты

Плагин отдаёт их только роли `antigravity-focus` в её собственной сессии.
Другим ролям инструменты не видны (`plugins/antigravity-focus/index.js:70`).

| Инструмент | Что делает |
|---|---|
| `focus_update_focus` | цель, критерий приёмки, ограничения, текущий фокус, подтверждение, блокер |
| `focus_update_steps` | упорядоченный план; `done` требует непустого `evidence` |
| `focus_record_checkpoint` | контрольная точка: `advanced`, `stalled`, `note` |
| `focus_read_route` | контрольные точки по порядку, страницами по 8 |
| `focus_find_user_words` | поиск фразы в доступных сообщениях пользователя этой сессии |
| `strict_edit` | замена блока `target → replacement`; падает, если `target` встречается 0 или 2+ раз |
| `write_new_file` | создание файла с родительскими каталогами; перезапись только с `overwrite: true` |

## Правила, которые включает слой

- Шаг `done` без `evidence` не сохраняется (`index.js:174`).
- После `strict_edit` или `write_new_file` шаг `done` блокируется до запуска `bash`
  с проверкой — сначала тест, потом статус (`index.js:177`).
- Две попытки подряд с `stalled` добавляют предупреждение в контекст и требуют
  сверки маршрута (`index.js:114`).
- Вывод инструмента длиннее 12 КБ и 80 строк обрезается: середина заменяется пометкой,
  начало и конец остаются (`index.js:299`).
- После четырёх `read`/`grep`/`glob` подряд в вывод добавляется подсказка про субагента.
- Состояние хранится по сессии в хранилище плагина и подмешивается в контекст и в сжатие.

## Роли слоя

| Роль | Режим | Когда |
|---|---|---|
| `antigravity-focus` | primary | работа по цели с планом шагов и железной проверкой |
| `evidence-scout` | subagent | read-only сбор фактов по локальным и внешним источникам |
| `code-reviewer` | subagent | read-only ревью заданного change set |
| `coder` | subagent | совместимая реализация; для новых задач предпочтителен `executor` |
| `deep-research` | subagent | тупиковые решения: варианты, риски, противоречия |

## Требования

- OpenCode **2.x**: плагин использует `ctx.tool.transform`, `ctx.session.hook` и `ctx.storage`.
  На 1.x он не загрузится.
- Node не нужен: OpenCode сам исполняет плагин.
- Модель в ролях не закреплена: задайте её локально в `opencode.jsonc`.

## Включить и выключить

По умолчанию `install.sh` и шаблоны подключают слой. Сразу с фокусом как агентом
по умолчанию:

```sh
sh install.sh --agent focus       # Linux / WSL, затем opencode
.\install.ps1 -Agent focus        # Windows
```

Выключить при установке:

```sh
sh install.sh --no-focus          # Linux / WSL
.\install.ps1 -NoFocus            # Windows
```

В уже установленном конфиге:

```sh
python3 scripts/profile.py both --focus      # включить
python3 scripts/profile.py both --no-focus   # выключить
python3 scripts/profile.py both --focus --agent focus   # и сделать агентом по умолчанию
python3 scripts/profile.py both --agent chati           # вернуть ЧАТИ
```

Выключение убирает путь из `plugins` в `opencode.jsonc` и переименовывает роль
в `agents/antigravity-focus.md.off`. Остальные роли слоя остаются на месте:
без вызывающего они не активируются.

## Границы

- Плагин меняет состояние только когда модель вызвала его инструменты.
  Это не смысловая гарантия и не копия закрытой реализации Google.
- `evidence` — обязательное поле, но не доказательство: проверять всё равно нужно.
- `strict_edit` пишет файл напрямую, без обхода прав OpenCode: права роли остаются в силе.

## Проверка

```sh
node --test plugins/antigravity-focus/tests/focus.test.mjs   # 8 тестов
python3 scripts/check.py                                     # роль, файлы, подключение
```

Оба запуска входят в CI (`.github/workflows/check.yml`).
