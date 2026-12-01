#!/usr/bin/env python3
"""Проверки сборки конфига из сущностей chati, zera, focus.

Запуск: python3 -m unittest discover -s tests -v
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKELETON = """{
  "default_agent": "chati",
  "instructions": [
    "{{CONFIG_DIR}}/style.md"
  ],
  "mcp": {
    "servers": {}
  }
}
"""


def load_config(repo: Path) -> dict:
    text = (repo / "opencode.jsonc").read_text(encoding="utf-8")
    text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    return json.loads(text)


def instruction_names(repo: Path) -> list:
    paths = load_config(repo)["instructions"]
    return [Path(p).name for p in paths]


class EntitiesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.mkdtemp(prefix="chati-zera-")
        self.repo = Path(self.tmp) / "repo"
        shutil.copytree(
            REPO,
            self.repo,
            ignore=shutil.ignore_patterns(".git", "node_modules", "*.off", ".profile", "opencode.jsonc", "AGENTS.local.md"),
        )
        (self.repo / "opencode.jsonc").write_text(SKELETON, encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_profile(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "scripts/profile.py", *args],
            cwd=self.repo,
            capture_output=True,
            text=True,
        )

    def exists(self, name: str) -> bool:
        return (self.repo / name).exists()

    def test_chati_and_zera_default(self) -> None:
        result = self.run_profile("chati", "zera")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for name in ("AGENTS.md", "style.md", "agents/chati.md", "agents/executor.md",
                     "ZERA.md", "core-rules.md", "skills/zera-cleanup"):
            self.assertTrue(self.exists(name), name)
        self.assertEqual(instruction_names(self.repo), ["style.md", "ZERA.md", "AGENTS.local.md"])
        config = load_config(self.repo)
        self.assertEqual(config["default_agent"], "chati")
        self.assertNotIn("plugins", config)
        self.assertTrue(self.exists("agents/chati.md"))
        self.assertFalse(self.exists("agents/chati.md.off"))
        self.assertTrue(self.exists("agents/antigravity-focus.md.off"))
        self.assertTrue(self.exists("plugins.off/antigravity-focus/index.js"))
        self.assertFalse(self.exists("plugins"))

    def test_zera_alone(self) -> None:
        result = self.run_profile("zera")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.exists("ZERA.md"))
        self.assertTrue(self.exists("skills/zera-cleanup"))
        self.assertTrue(self.exists("AGENTS.md.off"))
        self.assertTrue(self.exists("style.md"))
        self.assertTrue(self.exists("agents/chati.md.off"))
        self.assertEqual(instruction_names(self.repo), ["style.md", "core-rules.md", "ZERA.md", "AGENTS.local.md"])
        self.assertNotIn("default_agent", load_config(self.repo))

    def test_focus_and_zera(self) -> None:
        result = self.run_profile("focus", "zera")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for name in ("agents/antigravity-focus.md", "agents/evidence-scout.md", "agents/code-reviewer.md",
                     "agents/coder.md", "agents/deep-research.md"):
            self.assertTrue(self.exists(name), name)
        self.assertTrue(self.exists("agents/chati.md.off"))
        self.assertTrue(self.exists("AGENTS.md.off"))
        self.assertTrue(self.exists("plugins/antigravity-focus/index.js"))
        config = load_config(self.repo)
        self.assertEqual(config["default_agent"], "antigravity-focus")
        self.assertEqual(len(config["plugins"]), 1)
        self.assertTrue(config["plugins"][0].endswith("plugins/antigravity-focus"))
        self.assertEqual(instruction_names(self.repo), ["style.md", "core-rules.md", "ZERA.md", "AGENTS.local.md"])

    def test_focus_alone(self) -> None:
        result = self.run_profile("focus")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(instruction_names(self.repo), ["style.md", "AGENTS.local.md"])
        self.assertEqual(load_config(self.repo)["default_agent"], "antigravity-focus")

    def test_chati_and_focus_are_exclusive(self) -> None:
        before = (self.repo / "opencode.jsonc").read_text(encoding="utf-8")
        result = self.run_profile("chati", "focus")
        self.assertEqual(result.returncode, 2)
        self.assertIn("разные основные агенты", result.stdout)
        self.assertEqual((self.repo / "opencode.jsonc").read_text(encoding="utf-8"), before)
        self.assertTrue(self.exists("agents/chati.md"))
        self.assertFalse(self.exists("AGENTS.md.off"))

    def test_switch_between_agents(self) -> None:
        self.assertEqual(self.run_profile("focus", "zera").returncode, 0)
        self.assertEqual(self.run_profile("chati", "zera").returncode, 0)
        self.assertTrue(self.exists("agents/chati.md"))
        self.assertTrue(self.exists("agents/antigravity-focus.md.off"))
        config = load_config(self.repo)
        self.assertEqual(config["default_agent"], "chati")
        self.assertNotIn("plugins", config)

    def test_idempotent(self) -> None:
        self.assertEqual(self.run_profile("focus", "zera").returncode, 0)
        first = (self.repo / "opencode.jsonc").read_text(encoding="utf-8")
        self.assertEqual(self.run_profile("focus", "zera").returncode, 0)
        self.assertEqual((self.repo / "opencode.jsonc").read_text(encoding="utf-8"), first)
        self.assertEqual(len(load_config(self.repo)["plugins"]), 1)

    def test_restore_all(self) -> None:
        self.assertEqual(self.run_profile("zera").returncode, 0)
        self.assertTrue(self.exists("AGENTS.md.off"))
        self.assertEqual(self.run_profile("--restore").returncode, 0)
        self.assertTrue(self.exists("AGENTS.md"))
        self.assertTrue(self.exists("agents/chati.md"))
        self.assertTrue(self.exists("agents/antigravity-focus.md"))
        self.assertTrue(self.exists("plugins/antigravity-focus/index.js"))
        self.assertFalse(self.exists("plugins.off"))

    def test_partial_focus_is_refused(self) -> None:
        # «поставили плагин, а правила забыли»: частичная установка не применяется
        (self.repo / "agents" / "coder.md").unlink()
        result = self.run_profile("focus")
        self.assertEqual(result.returncode, 1)
        self.assertIn("неполный набор", result.stdout)
        self.assertTrue(self.exists("AGENTS.md"))
        self.assertFalse(self.exists("plugins.off"))
        self.assertTrue(self.exists("agents/antigravity-focus.md"))

    def test_status_reports_partial_focus(self) -> None:
        (self.repo / "agents" / "evidence-scout.md").unlink()
        result = self.run_profile("--status")
        self.assertEqual(result.returncode, 1)
        self.assertIn("НЕПОЛНЫЙ", result.stdout)
        self.assertIn("--restore", result.stdout)

    def test_focus_install_is_one_step(self) -> None:
        result = self.run_profile("focus", "zera")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for name in ("plugins/antigravity-focus/index.js", "plugins/antigravity-focus/tests/focus.test.mjs",
                     "agents/antigravity-focus.md", "agents/evidence-scout.md", "agents/code-reviewer.md",
                     "agents/coder.md", "agents/deep-research.md"):
            self.assertTrue(self.exists(name), name)
        config = load_config(self.repo)
        self.assertEqual(config["default_agent"], "antigravity-focus")
        self.assertEqual(len(config["plugins"]), 1)

    def test_unknown_entity(self) -> None:
        result = self.run_profile("chati", "nope")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Неизвестная сущность", result.stdout)


if __name__ == "__main__":
    unittest.main()
