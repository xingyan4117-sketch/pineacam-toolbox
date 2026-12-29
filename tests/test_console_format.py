#!/usr/bin/env python3
"""Console formatting helpers tested off-board; actual pixels are verified on the board."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "toolbox_console"))
import main as console


class ConsoleFormatTest(unittest.TestCase):
    def test_telemetry_formatting(self):
        self.assertEqual(console.fmt_temp(30.44), "30.4°C")
        self.assertEqual(console.fmt_temp(None), "--")
        self.assertEqual(console.fmt_mem(290), "290 MB")
        self.assertEqual(console.fmt_mem("bad"), "--")
        self.assertEqual(console.fmt_uptime(5865), "1h 37m")
        self.assertEqual(console.fmt_uptime(75), "1m 15s")
        self.assertEqual(console.fmt_uptime(-1), "--")
        self.assertEqual(console.fmt_load([2.40625, 1.2, 0.9]), "2.41")
        self.assertEqual(console.fmt_load(None), "--")

    def test_latest_tool_event_ignores_banner_and_traceback(self):
        sample = "\n".join([
            "22:25:45 pineacam tools 监听 http://127.0.0.1:8000  dryrun=False token=无",
            "Traceback (most recent call last):",
            "  ValueError: signal only works in main thread",
            '22:35:26 /servo {"angle": 90} -> 已把舵机转到 90 度',
            '22:40:49 /sysinfo {} -> {"uptime_s": 5654, "mem_available_mb": 289}',
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tools.log"
            path.write_text(sample, encoding="utf-8")
            event = console.last_tool_event(str(path))
        self.assertTrue(event.startswith("/sysinfo {} ->"))
        self.assertNotIn("ValueError", event)

    def test_missing_log_is_readable_fallback(self):
        self.assertEqual(console.last_tool_event("/no/such/tools.log"), "等待工具调用记录")

    def test_fit_leaves_short_text_unchanged(self):
        self.assertEqual(console.fit("短文本", 15, 500), "短文本")


if __name__ == "__main__":
    unittest.main(verbosity=2)
