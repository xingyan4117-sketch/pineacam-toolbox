#!/usr/bin/env python3
"""离线验证 merge_o5_config.py：首次复制、幂等更新与备份，不碰真实 Harness。"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "board" / "merge_o5_config.py"
SNIPPET = ROOT / "board" / "o5_tools_snippet.json"


class MergeConfigTest(unittest.TestCase):
    def test_copy_merge_idempotent_and_backup(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            base = Path(tmp)
            app = base / "app"
            app.mkdir()
            (app / "config.example.json").write_text(json.dumps({
                "foreground": {"mode": "omni"},
                "tools": {"custom": {"http": [{"name": "obsolete_tool", "url": "http://127.0.0.1:9/x"}]}},
            }), encoding="utf-8")
            config = base / "o5_config.json"
            cmd = [sys.executable, "-X", "utf8", str(SCRIPT), "--app-dir", str(app),
                   "--config", str(config), "--snippet", str(SNIPPET)]

            first = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=10)
            self.assertEqual(first.returncode, 0, first.stderr)
            data = json.loads(config.read_text(encoding="utf-8"))
            names = [t["name"] for t in data["tools"]["custom"]["http"]]
            self.assertEqual(names, ["obsolete_tool", "agv_command", "take_photo", "get_board_status"])
            self.assertEqual(data["foreground"]["mode"], "omni")

            second = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=10)
            self.assertEqual(second.returncode, 0, second.stderr)
            again = json.loads(config.read_text(encoding="utf-8"))
            self.assertEqual([t["name"] for t in again["tools"]["custom"]["http"]], names)
            backups = list(base.glob("o5_config.json.bak-*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(again["tools"]["custom"]["http"][0]["name"], "obsolete_tool")

    def test_explicit_replace_order_duplicates_and_backup(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            config = Path(tmp) / "config.json"
            snippet = Path(tmp) / "snippet.json"
            original = {"other": 1, "tools": {"custom": {"extra": True, "http": [
                {"name": "obsolete_tool"}, {"name": "b"}, {"name": "b"}]}}}
            config.write_text(json.dumps(original), encoding="utf-8")
            before = config.read_bytes()
            cmd = [sys.executable, "-X", "utf8", str(SCRIPT), "--config", str(config),
                   "--snippet", str(snippet), "--replace-http-tools"]
            snippet.write_text("{}", encoding="utf-8")
            self.assertNotEqual(subprocess.run(cmd, capture_output=True, timeout=10).returncode, 0)
            self.assertEqual(config.read_bytes(), before)
            items = [{"name": "a"}, {"name": "b"}, {"name": "a", "version": 2}]
            snippet.write_text(json.dumps({"tools": {"custom": {"http": items}}}), encoding="utf-8")
            subprocess.run(cmd + ["--dry-run"], check=True, capture_output=True, timeout=10)
            self.assertEqual(config.read_bytes(), before)
            self.assertFalse(list(Path(tmp).glob("config.json.bak-*")))
            subprocess.run(cmd, check=True, capture_output=True, timeout=10)
            self.assertEqual(next(Path(tmp).glob("config.json.bak-*")).read_bytes(), before)
            original["tools"]["custom"]["http"] = [items[2], items[1]]
            self.assertEqual(json.loads(config.read_text(encoding="utf-8")), original)

    def test_update_existing_tool_by_name_not_duplicate(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            base = Path(tmp)
            app = base / "app"
            app.mkdir()
            (app / "config.example.json").write_text(json.dumps({
                "tools": {"custom": {"http": [{"name": "agv_command", "url": "http://old", "description": "old"}]}}
            }), encoding="utf-8")
            config = base / "o5_config.json"
            cmd = [sys.executable, "-X", "utf8", str(SCRIPT), "--app-dir", str(app),
                   "--config", str(config), "--snippet", str(SNIPPET)]
            result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(config.read_text(encoding="utf-8"))
            tools = [t for t in data["tools"]["custom"]["http"] if t["name"] == "agv_command"]
            self.assertEqual(len(tools), 1)
            tool = tools[0]
            self.assertEqual(tool["url"], "http://127.0.0.1:8000/agv/command")
            self.assertIn("DRAFT", tool["description"])
            self.assertTrue(tool["foreground"])
            self.assertFalse(tool["background"])
            self.assertEqual(tool["parameters"]["required"], ["action"])
            self.assertEqual(tool["parameters"]["properties"]["action"]["enum"],
                             ["forward", "backward", "left", "right", "stop", "estop"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
