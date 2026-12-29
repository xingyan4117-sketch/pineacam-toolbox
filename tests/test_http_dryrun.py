#!/usr/bin/env python3
"""电脑端回归：启动真实 tools_server.py，在 SERVO_DRYRUN=1 下验 HTTP 契约。"""

import json
import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "board" / "tools_server.py"


class ToolsServerDryRunTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            cls.port = probe.getsockname()[1]
        env = dict(os.environ)
        env.update({"HOST": "127.0.0.1", "PORT": str(cls.port), "SERVO_DRYRUN": "1"})
        cls.proc = subprocess.Popen(
            [sys.executable, str(SERVER)], cwd=str(ROOT), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        deadline = time.time() + 8
        while time.time() < deadline:
            if cls.proc.poll() is not None:
                raise RuntimeError("tools_server exited early with %s" % cls.proc.returncode)
            try:
                with urllib.request.urlopen(cls.url("/health"), timeout=1) as r:
                    if r.status == 200:
                        return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError("tools_server did not become healthy")

    @classmethod
    def tearDownClass(cls):
        if cls.proc.poll() is None:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait(timeout=3)

    @classmethod
    def url(cls, path):
        return "http://127.0.0.1:%d%s" % (cls.port, path)

    def post(self, path, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if not isinstance(payload, bytes) else payload
        req = urllib.request.Request(self.url(path), data=data, method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.status, r.read().decode("utf-8")

    def test_health(self):
        with urllib.request.urlopen(self.url("/health"), timeout=3) as r:
            self.assertEqual(r.status, 200)
            body = json.loads(r.read().decode())
            self.assertIs(body["ok"], True)
            self.assertIsInstance(body["ts"], int)

    def test_servo_90_dryrun_receipt(self):
        status, text = self.post("/servo", {"angle": 90})
        self.assertEqual(status, 200)
        self.assertIn("7.50%", text)
        self.assertIn("90", text)

    def test_servo_is_clamped(self):
        status, high = self.post("/servo", {"angle": 999})
        self.assertEqual(status, 200)
        self.assertIn("180", high)
        self.assertIn("12.50%", high)
        status, low = self.post("/servo", {"angle": -50})
        self.assertEqual(status, 200)
        self.assertIn("0", low)
        self.assertIn("2.50%", low)

    def test_sysinfo_returns_json_without_fake_values(self):
        status, text = self.post("/sysinfo", {})
        self.assertEqual(status, 200)
        body = json.loads(text)
        self.assertIsInstance(body, dict)
        if "note" in body:
            self.assertEqual(body.get("uptime_s"), None)
        for key in ("uptime_s", "mem_available_mb", "soc_temp_c", "load"):
            if key in body:
                self.assertIsInstance(body[key], (int, float, list))

    def test_unknown_route_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post("/not-a-tool", {})
        self.assertEqual(ctx.exception.code, 404)

    def test_bad_json_400(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.post("/servo", b"{not json")
        self.assertEqual(ctx.exception.code, 400)

    def test_exec_disabled_by_default(self):
        status, text = self.post("/exec", {"cmd": "echo should-not-run"})
        self.assertEqual(status, 200)
        self.assertIn("未开启", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
