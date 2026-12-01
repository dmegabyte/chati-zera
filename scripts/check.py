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

# 3. Сущности: файлы из ENTITIES существуют, плагин фокуса подключён скриптом
profile = root / "scripts" / "profile.py"
if profile.is_file():
    import ast

    tree = ast.parse(profile.read_text(encoding="utf-8"))
    entities = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "ENTITIES" for t in node.targets):
            entities = ast.literal_eval(node.value)
    if not entities:
        errors.append("scripts/profile.py: не найден словарь ENTITIES")
    for name, data in entities.items():
        for item in data.get("files", []):
            live, off = root / item, root / (item + ".off")
            if not live.exists() and not off.exists():
                errors.append(f"сущность {name}: нет файла {item}")
        if "plugin" in data:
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

if errors:
    print("\n".join(errors))
    sys.exit(1)

print("ok: ссылки, frontmatter, json")
