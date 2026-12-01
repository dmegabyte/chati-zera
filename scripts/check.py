#!/usr/bin/env python3
"""Проверки публичного репозитория: ссылки, frontmatter, JSON-шаблоны.

Запуск: python3 scripts/check.py
"""
import json
import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
errors = []


def rel(path: Path) -> str:
    return str(path.relative_to(root))


# 1. Внутренние ссылки в markdown
for path in root.rglob("*.md"):
    if ".git" in path.parts:
        continue
    text = path.read_text(encoding="utf-8")
    for match in re.finditer(r"\[[^\]]*\]\(([^)]+)\)", text):
        target = match.group(1).split("#")[0]
        if not target or target.startswith(("http://", "https://", "mailto:")):
            continue
        if not (path.parent / target).exists():
            errors.append(f"{rel(path)}: ссылка не найдена: {target}")

# 2. Frontmatter ролей и скиллов
for folder in ("agents", "skills"):
    base = root / folder
    if not base.exists():
        continue
    for path in base.rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            errors.append(f"{rel(path)}: нет frontmatter")
            continue
        block = text.split("---", 2)[1]
        if "name:" not in block and "description:" not in block:
            errors.append(f"{rel(path)}: нет name или description")

# 3. Сущности: файлы на месте и состояние цельное
profile = root / "scripts" / "profile.py"
entities = {}
if profile.is_file():
    import ast

    tree = ast.parse(profile.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "ENTITIES" for t in node.targets):
            entities = ast.literal_eval(node.value)
    if not entities:
        errors.append("scripts/profile.py: не найден словарь ENTITIES")


def entity_state(name: str) -> str:
    files = entities[name]["files"]
    live = [item for item in files if (root / item).exists()]
    off = [item for item in files if (root / (item + ".off")).exists()]
    missing = [item for item in files if not (root / item).exists() and not (root / (item + ".off")).exists()]
    if missing:
        errors.append(f"сущность {name}: нет файлов {', '.join(missing)}")
        return "broken"
    if live and off:
        errors.append(f"сущность {name}: частичное состояние — плагин и правила нельзя ставить по отдельности")
        return "broken"
    return "on" if live else "off"


states = {name: entity_state(name) for name in entities}

for name, data in entities.items():
    if "plugin" not in data:
        continue
    plugin = root / data["plugin"]
    if not plugin.exists() and (root / "plugins.off" / plugin.name).exists():
        plugin = root / "plugins.off" / plugin.name
    for required in ("index.js", "README.md", "tests/focus.test.mjs"):
        if not (plugin / required).is_file():
            errors.append(f"{data['plugin']}: нет {required}")
    index = plugin / "index.js"
    if index.is_file():
        agent = re.search(r"const AGENT = '([^']+)'", index.read_text(encoding="utf-8"))
        if not agent:
            errors.append(f"{data['plugin']}/index.js: нет константы AGENT")
        elif not any((root / folder / f"{agent.group(1)}.md").is_file() for folder in ("agents", "agents.off")):
            errors.append(f"{data['plugin']}: нет роли agents/{agent.group(1)}.md")

# 4. JSONC-шаблоны
for path in root.rglob("*.jsonc"):
    if ".git" in path.parts:
        continue
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    try:
        json.loads(text)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"{rel(path)}: невалидный JSON: {exc}")

# 5. Состав opencode.jsonc совпадает с состоянием сущностей
config_path = root / "opencode.jsonc"
if entities and config_path.is_file():
    try:
        text = config_path.read_text(encoding="utf-8")
        text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
        text = re.sub(r",(\s*[}\]])", r"\1", text)
        config = json.loads(text)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"opencode.jsonc: невалидный JSON: {exc}")
    else:
        expected = []
        if states.get("zera") == "on":
            if states.get("chati") != "on":
                expected.append("core-rules.md")
            expected.append("ZERA.md")
        if states.get("chati") == "on":
            expected.append("chati-style.md")
        expected.append("AGENTS.local.md")
        actual = [Path(item).name for item in config.get("instructions", [])]
        if actual != expected:
            errors.append(f"opencode.jsonc: instructions {actual}, ожидалось {expected}")

        want_agent = "chati" if states.get("chati") == "on" else (
            "antigravity-focus" if states.get("focus") == "on" else None
        )
        if config.get("default_agent") != want_agent:
            errors.append(f"opencode.jsonc: default_agent {config.get('default_agent')!r}, ожидалось {want_agent!r}")

        focus_entry = [item for item in config.get("plugins", []) if item.endswith("plugins/antigravity-focus")]
        if bool(focus_entry) != (states.get("focus") == "on"):
            errors.append("opencode.jsonc: plugins не совпадает с состоянием сущности focus")

if errors:
    print("\n".join(errors))
    sys.exit(1)

print("ok: ссылки, frontmatter, json")
