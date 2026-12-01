#!/usr/bin/env python3
"""Переключение режимов chati-zera: chati | zera | both.

- Меняет состав `instructions` в opencode.jsonc.
- Включает и выключает каталоги `agents/` и `skills/`, переименовывая их в `*.off`.
- В режиме `zera` убирает `AGENTS.md` (правила персоны), переименовывая его в `AGENTS.chati.md`.
- Включает и выключает инструменты фокуса: путь в `plugins` и роль `antigravity-focus`.
- Записывает выбранный режим в `.profile`.

Запуск: python3 scripts/profile.py chati|zera|both [--focus|--no-focus] [--agent NAME]
"""
import re
import sys
from pathlib import Path

MODES = {
    "chati": {"agents": True, "skills": False, "zera": False},
    "zera": {"agents": False, "skills": True, "zera": True},
    "both": {"agents": True, "skills": True, "zera": True},
}

FOCUS_DIR = "plugins/antigravity-focus"
FOCUS_AGENT = "agents/antigravity-focus.md"

root = Path(__file__).resolve().parent.parent
config = root / "opencode.jsonc"


def toggle_dir(name: str, enabled: bool) -> None:
    live = root / name
    off = root / f"{name}.off"
    if enabled:
        if off.is_dir() and not live.is_dir():
            off.rename(live)
        elif off.is_dir() and live.is_dir():
            print(f"warning: {name} и {name}.off существуют одновременно")
    else:
        if live.is_dir() and not off.is_dir():
            live.rename(off)


def toggle_file(live_name: str, off_name: str, enabled: bool) -> None:
    live = root / live_name
    off = root / off_name
    if enabled:
        if off.exists() and not live.exists():
            off.rename(live)
        elif off.exists() and live.exists():
            print(f"warning: {live_name} и {off_name} существуют одновременно")
    else:
        if live.exists() and not off.exists():
            live.rename(off)


def instructions(mode: dict) -> str:
    files = []
    if not mode["agents"]:
        files.append("core-rules.md")
    if mode["zera"]:
        files.append("ZERA.md")
    if mode["agents"]:
        files.append("chati-style.md")
    files.append("AGENTS.local.md")
    body = ",\n".join('    "{{DIR}}/' + f + '"' for f in files)
    return f'"instructions": [\n{body}\n  ],'


def set_focus(text: str, enabled: bool) -> str:
    entry = f"{root.as_posix()}/{FOCUS_DIR}"
    match = re.search(r'"plugins"\s*:\s*\[(.*?)\]', text, flags=re.S)
    if match:
        items = [s for s in re.findall(r'"([^"]+)"', match.group(1)) if not s.endswith(FOCUS_DIR)]
        if enabled:
            items.insert(0, entry)
        block = '"plugins": []' if not items else '"plugins": [\n' + ",\n".join(f'    "{i}"' for i in items) + "\n  ]"
        return text[: match.start()] + block + text[match.end():]
    if not enabled:
        return text
    index = text.rstrip().rfind("}")
    head = text[:index].rstrip()
    if not head.endswith((",", "{")):
        head += ","
    block = f'\n  "plugins": [\n    "{entry}"\n  ],\n'
    return head + block + text[index:]


def set_default_agent(text: str, name: str) -> str:
    if re.search(r'"default_agent"\s*:\s*"[^"]*"', text):
        return re.sub(r'("default_agent"\s*:\s*)"[^"]*"', lambda m: m.group(1) + f'"{name}"', text, count=1)
    index = text.rstrip().rfind("}")
    head = text[:index].rstrip()
    if not head.endswith((",", "{")):
        head += ","
    return head + f'\n  "default_agent": "{name}",\n' + text[index:]


def main() -> int:
    args = sys.argv[1:]
    focus = None
    agent = None
    names = []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--focus":
            focus = True
        elif arg == "--no-focus":
            focus = False
        elif arg == "--agent":
            if index + 1 >= len(args):
                print("--agent требует имя роли")
                return 2
            agent = args[index + 1]
            index += 1
        else:
            names.append(arg)
        index += 1
    if len(names) != 1 or names[0] not in MODES:
        print("usage: python3 scripts/profile.py chati|zera|both [--focus|--no-focus] [--agent NAME]")
        return 2
    name = names[0]
    mode = MODES[name]

    if not mode["agents"] and focus:
        print("warning: режим без агентов — инструменты фокуса выключены")
        focus = False

    if agent:
        agent = {"focus": "antigravity-focus"}.get(agent, agent)
        if not mode["agents"]:
            print("warning: режим без агентов — default_agent не менялся")
            agent = None
        elif agent == "antigravity-focus" and focus is False:
            print("warning: фокус выключен — роль antigravity-focus останется без инструментов")

    toggle_dir("agents", mode["agents"])
    toggle_dir("skills", mode["skills"])
    toggle_file("AGENTS.md", "AGENTS.chati.md", mode["agents"])
    toggle_dir("plugins", True)

    if config.exists():
        text = config.read_text(encoding="utf-8")
        text = text.replace("{{CONFIG_DIR}}", root.as_posix()).replace("{{DIR}}", root.as_posix())
        block = instructions(mode).replace("{{DIR}}", root.as_posix())
        text, count = re.subn(r'"instructions":\s*\[.*?\],', block, text, count=1, flags=re.S)
        if count == 0:
            print("warning: блок instructions не найден в opencode.jsonc")
        if focus is not None:
            text = set_focus(text, focus)
        if agent:
            text = set_default_agent(text, agent)
        has_focus = root.as_posix() + "/" + FOCUS_DIR in text
        config.write_text(text, encoding="utf-8")
    else:
        has_focus = focus if focus is not None else True
        print("warning: opencode.jsonc не найден — режим применён только к каталогам")

    if focus is not None and mode["agents"]:
        toggle_file(FOCUS_AGENT, FOCUS_AGENT + ".off", focus)
    elif not (root / FOCUS_AGENT).exists() and (root / (FOCUS_AGENT + ".off")).exists():
        has_focus = False

    (root / ".profile").write_text(name + "\n", encoding="utf-8")
    print(
        f"режим: {name} | агенты: {'вкл' if mode['agents'] else 'выкл'} | "
        f"скиллы: {'вкл' if mode['skills'] else 'выкл'} | ZERA: {'вкл' if mode['zera'] else 'выкл'} | "
        f"фокус: {'вкл' if has_focus else 'выкл'}"
        + (f" | агент по умолчанию: {agent}" if agent else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
