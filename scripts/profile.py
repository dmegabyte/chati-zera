#!/usr/bin/env python3
"""Сборка конфига из трёх независимых сущностей: chati, zera, focus.

Запуск: python3 scripts/profile.py [chati] [zera] [focus]

Что делает:
- включает и выключает файлы каждой сущности, переименовывая их в `*.off`;
- собирает блок `instructions` из включённых сущностей;
- ставит `default_agent` по включённой сущности-агенту;
- подключает или отключает плагин фокуса в `plugins`.

Ограничение: `chati` и `focus` — два разных основных агента, вместе не включаются.
`zera` — принцип, сочетается с любой из них и работает сам по себе.
"""
import re
import sys
from pathlib import Path

ENTITIES = {
    "chati": {
        "files": ["AGENTS.md", "chati-style.md", "agents/chati.md", "agents/executor.md"],
        "agent": "chati",
    },
    "zera": {
        "files": ["ZERA.md", "core-rules.md", "skills/zera-cleanup"],
    },
    "focus": {
        "files": [
            "agents/antigravity-focus.md",
            "agents/evidence-scout.md",
            "agents/code-reviewer.md",
            "agents/coder.md",
            "agents/deep-research.md",
            "plugins",
        ],
        "plugin": "plugins/antigravity-focus",
        "agent": "antigravity-focus",
    },
}

EXCLUSIVE = ("chati", "focus")

root = Path(__file__).resolve().parent.parent
config = root / "opencode.jsonc"


def rel(path: Path) -> str:
    return path.relative_to(root).as_posix()


def migrate() -> None:
    """Переносит состояние старой раскладки (каталоги целиком) в новую."""
    legacy = {"AGENTS.chati.md": "AGENTS.md", "agents.off": "agents", "skills.off": "skills"}
    for old, new in legacy.items():
        old_path, new_path = root / old, root / new
        if old_path.exists() and not new_path.exists():
            old_path.rename(new_path)


def toggle(name: str, enabled: bool) -> None:
    live, off = root / name, root / (name + ".off")
    if enabled:
        if off.exists() and not live.exists():
            off.rename(live)
        elif off.exists() and live.exists():
            print(f"warning: {name} и {name}.off существуют одновременно")
    else:
        if live.exists() and not off.exists():
            live.rename(off)


def instructions(enabled: set) -> str:
    files = []
    if "zera" in enabled:
        if "chati" not in enabled:
            files.append("core-rules.md")
        files.append("ZERA.md")
    if "chati" in enabled:
        files.append("chati-style.md")
    files.append("AGENTS.local.md")
    body = ",\n".join(f'    "{{{{DIR}}}}/{name}"' for name in files)
    return f'"instructions": [\n{body}\n  ],'


def set_focus_plugin(text: str, enabled: bool) -> str:
    entry = f"{root.as_posix()}/{ENTITIES['focus']['plugin']}"
    match = re.search(r'"plugins"\s*:\s*\[(.*?)\]', text, flags=re.S)
    if match:
        items = [s for s in re.findall(r'"([^"]+)"', match.group(1)) if not s.endswith(ENTITIES["focus"]["plugin"])]
        if enabled:
            items.insert(0, entry)
        if not items:
            return remove_key(text, "plugins")
        block = '"plugins": [\n' + ",\n".join(f'    "{i}"' for i in items) + "\n  ]"
        return text[: match.start()] + block + text[match.end():]
    if not enabled:
        return text
    index = text.rstrip().rfind("}")
    head = text[:index].rstrip()
    if not head.endswith((",", "{")):
        head += ","
    block = f'\n  "plugins": [\n    "{entry}"\n  ],\n'
    return head + block + text[index:]


def remove_key(text: str, key: str) -> str:
    match = re.search(r'\n?[ \t]*"' + key + r'"\s*:\s*(\[.*?\]|"[^"]*")\s*,?', text, flags=re.S)
    if not match:
        return text
    before, after = text[: match.start()], text[match.end():]
    if after.lstrip().startswith(("}", "]")):
        before = before.rstrip()
        if before.endswith(","):
            before = before[:-1]
        return before + after
    return before + after


def set_default_agent(text: str, name) -> str:
    if name is None:
        return remove_key(text, "default_agent")
    if re.search(r'"default_agent"\s*:\s*"[^"]*"', text):
        return re.sub(r'("default_agent"\s*:\s*)"[^"]*"', lambda m: m.group(1) + f'"{name}"', text, count=1)
    index = text.rstrip().rfind("}")
    head = text[:index].rstrip()
    if not head.endswith((",", "{")):
        head += ","
    return head + f'\n  "default_agent": "{name}",\n' + text[index:]


def default_agent(enabled: set):
    for name in EXCLUSIVE:
        if name in enabled:
            return ENTITIES[name]["agent"]
    return None


def restore_all() -> None:
    for data in ENTITIES.values():
        for path in data["files"]:
            toggle(path, True)


def state_of(name: str):
    """on | off | partial и список отсутствующих файлов."""
    data = ENTITIES[name]
    live = [item for item in data["files"] if (root / item).exists()]
    off = [item for item in data["files"] if (root / (item + ".off")).exists()]
    missing = [
        item for item in data["files"]
        if not (root / item).exists() and not (root / (item + ".off")).exists()
    ]
    if missing:
        return "partial", missing
    if live and off:
        return "partial", [item for item in data["files"] if (root / (item + ".off")).exists()]
    return ("on" if live else "off"), []


def current() -> set:
    return {
        name for name, data in ENTITIES.items()
        if any((root / f).exists() for f in data["files"])
    }


def main() -> int:
    args = sys.argv[1:]
    if args in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    if args == ["--status"]:
        broken = False
        for name in ENTITIES:
            state, missing = state_of(name)
            if state == "on":
                print(f"{name}: включён")
            elif state == "off":
                print(f"{name}: выключен")
            else:
                broken = True
                print(f"{name}: НЕПОЛНЫЙ — нет {', '.join(missing)}")
                print(f"  вернуть файлы: python3 scripts/profile.py --restore")
        enabled = {name for name in ENTITIES if state_of(name)[0] == "on"}
        print("агент по умолчанию: " + (default_agent(enabled) or "встроенный"))
        return 1 if broken else 0
    if args == ["--restore"]:
        migrate()
        restore_all()
        print("все файлы сущностей возвращены на место")
        return 0

    names = []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--mode":
            if index + 1 >= len(args):
                print("--mode требует chati, zera или both")
                return 2
            legacy = {"chati": ["chati"], "zera": ["zera"], "both": ["chati", "zera"]}
            mode = args[index + 1]
            if mode not in legacy:
                print("--mode: допустимо chati, zera или both")
                return 2
            names.extend(legacy[mode])
            index += 1
        elif arg.startswith("-"):
            print(f"Неизвестный параметр: {arg}")
            return 2
        else:
            names.append(arg)
        index += 1

    if not names:
        print(__doc__.strip())
        return 2
    unknown = [name for name in names if name not in ENTITIES]
    if unknown:
        print(f"Неизвестная сущность: {', '.join(unknown)}. Допустимо: chati, zera, focus")
        return 2

    enabled = set(names)
    both = [name for name in EXCLUSIVE if name in enabled]
    if len(both) > 1:
        print(
            "chati и focus — разные основные агенты: включите один из них.\n"
            "  python3 scripts/profile.py chati [zera]\n"
            "  python3 scripts/profile.py focus [zera]"
        )
        return 2

    migrate()

    broken = False
    for name in enabled:
        state, missing = state_of(name)
        if state == "partial":
            broken = True
            print(f"{name}: неполный набор — нет {', '.join(missing)}")
            print("Установка не выполнена. Верните файлы: python3 scripts/profile.py --restore")
    if broken:
        return 1

    for name, data in ENTITIES.items():
        for path in data["files"]:
            toggle(path, name in enabled)

    if config.exists():
        text = config.read_text(encoding="utf-8")
        text = text.replace("{{CONFIG_DIR}}", root.as_posix()).replace("{{DIR}}", root.as_posix())
        block = instructions(enabled).replace("{{DIR}}", root.as_posix())
        text, count = re.subn(r'"instructions":\s*\[.*?\],', block, text, count=1, flags=re.S)
        if count == 0:
            print("warning: блок instructions не найден в opencode.jsonc")
        text = set_focus_plugin(text, "focus" in enabled)
        text = set_default_agent(text, default_agent(enabled))
        config.write_text(text, encoding="utf-8")
    else:
        print("warning: opencode.jsonc не найден — сущности применены только к файлам")

    (root / ".profile").write_text(" ".join(sorted(enabled)) + "\n", encoding="utf-8")
    agent = default_agent(enabled) or "встроенный"
    print(f"сущности: {', '.join(sorted(enabled))} | агент по умолчанию: {agent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
