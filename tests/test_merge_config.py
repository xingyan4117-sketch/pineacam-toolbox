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
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            app = base / "app"
            app.mkdir()
            (app / "config.example.json").write_text(json.dumps({
                "foreground": {"mode": "omni"},
                "tools": {"custom": {"http": [{"name": "keep_me", "url": "http://127.0.0.1:9/x"}]}},
            }), encoding="utf-8")
            config = base / "o5_config.json"
            cmd = [sys.executable, str(SCRIPT), "--app-dir", str(app), "--config", str(config), "--snippet", str(SNIPPET)]

            first = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=10)
            self.assertEqual(first.returncode, 0, first.stderr)
            data = json.loads(config.read_text(encoding="utf-8"))
            names = [t["name"] for t in data["tools"]["custom"]["http"]]
            self.assertEqual(names, ["keep_me", "set_servo", "take_photo", "get_board_status"])
            self.assertEqual(data["foreground"]["mode"], "omni")

            second = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=10)
            self.assertEqual(second.returncode, 0, second.stderr)
            again = json.loads(config.read_text(encoding="utf-8"))
            self.assertEqual([t["name"] for t in again["tools"]["custom"]["http"]], names)
            backups = list(base.glob("o5_config.json.bak-*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(again["tools"]["custom"]["http"][0]["name"], "keep_me")

    def test_update_existing_tool_by_name_not_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            app = base / "app"
            app.mkdir()
            (app / "config.example.json").write_text(json.dumps({
                "tools": {"custom": {"http": [{"name": "set_servo", "url": "http://old", "description": "old"}]}}
            }), encoding="utf-8")
            config = base / "o5_config.json"
            cmd = [sys.executable, str(SCRIPT), "--app-dir", str(app), "--config", str(config), "--snippet", str(SNIPPET)]
            result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(config.read_text(encoding="utf-8"))
            tools = [t for t in data["tools"]["custom"]["http"] if t["name"] == "set_servo"]
            self.assertEqual(len(tools), 1)
            self.assertEqual(tools[0]["url"], "http://127.0.0.1:8000/servo")
            self.assertIn("0-180", tools[0]["description"])
            self.assertEqual(tools[0]["parameters"]["properties"]["angle"]["minimum"], 0)
            self.assertEqual(tools[0]["parameters"]["properties"]["angle"]["maximum"], 180)


if __name__ == "__main__":
    unittest.main(verbosity=2)
