"""Test-only HTTP transport recording. No hardware, looped-back frames or ACKs."""
import http.client
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from board import agv_protocol, tools_server

ROOT = Path(__file__).resolve().parents[1]


class RecordingTransport:
    def __init__(self):
        self.writes = []
        self.pending = b""
        self.write_count = 17
        self.read_error = False
        self.timeouts = []

    def write(self, wire):
        self.writes.append(wire)
        return self.write_count

    def read(self, size, timeout):
        self.timeouts.append(timeout)
        if self.read_error:
            raise OSError("read failed")
        result, self.pending = self.pending[:size], self.pending[size:]
        if not result and timeout:
            time.sleep(timeout / 1000)
        return result


class ServerTest(unittest.TestCase):
    def test_default_posix_all_actions_and_release(self):
        # Exercise the production selection and HTTP paths; replace only the device.
        self.server.agv = tools_server.AgvLink()
        with patch.object(tools_server, "PosixPort", return_value=self.transport) as port:
            self.request("/agv/status")
            port.assert_not_called()
            for seq, action in enumerate(("stop", "forward", "backward", "left", "right", "estop")):
                event = self.request("/agv/command", {"action": action})
                self.assertEqual(event["backend"], "posix-termios")
                self.assertTrue(event["transport_ok"])
                self.assertIsNone(event["peer_ack"])
                self.assertEqual(self.transport.writes[seq], agv_protocol.frame_for_action(action, seq).encode()[0])
            port.assert_called_once_with("/dev/ttyS4")
            self.request("/agv/release", {"action": "forward"}, status=400)
            self.assertTrue(self.request("/agv/status")["uart_open"])
            with patch.object(self.transport, "close", create=True) as close:
                state = self.request("/agv/release", {})
                close.assert_called_once_with()
            self.assertFalse(state["uart_open"])
            self.assertEqual(state["tx_frames"], 6)
            self.assertEqual(len(self.transport.writes), 6)
            self.assertEqual(len(self.records()), 6)

    def test_busy_posix_never_sends_or_retries(self):
        self.server.agv = tools_server.AgvLink()
        with patch.object(tools_server, "PosixPort", side_effect=OSError("busy")) as port:
            for action in ("stop", "forward"):
                result = self.request("/agv/command", {"action": action}, status=503)
                self.assertIn("busy", result["error"])
                self.assertFalse(result["transport_ok"])
                self.assertIsNone(result["peer_ack"])
            self.assertEqual(port.call_count, 2)
        self.assertEqual(self.request("/agv/status")["tx_frames"], 0)

    def test_owner_scan_exempts_only_our_fd(self):
        pid = str(os.getpid())
        with patch.object(os, "listdir", side_effect=[[pid], ["5"], [pid], ["5", "6"]]), \
             patch.object(os, "readlink", return_value="/dev/ttyS4", create=True):
            tools_server.check_owner("/dev/ttyS4", 5)
            with self.assertRaisesRegex(OSError, "in use"):
                tools_server.check_owner("/dev/ttyS4", 5)

    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(folder.cleanup)
        self.log = Path(folder.name) / "logs" / "agv.log"
        self.enterContext(patch.dict(os.environ, {"AGV_LOG_PATH": str(self.log)}, clear=True))
        self.enterContext(patch.object(tools_server, "TOKEN", ""))
        self.enterContext(patch.object(tools_server, "log"))
        self.transport = RecordingTransport()
        self.server = tools_server.make_server(0, test_transport=self.transport)
        worker = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join, 2)
        self.addCleanup(self.server.shutdown)

    def request(self, path, body=None, *, status=200, headers=None, text=False):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=2)
        try:
            data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
            conn.request("GET" if data is None else "POST", path, data, headers or {})
            reply = conn.getresponse()
            result = reply.read().decode()
            self.assertEqual(reply.status, status, result)
            return result if text else json.loads(result)
        finally:
            conn.close()

    def records(self):
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def test_health_and_idle_status(self):
        self.assertIs(self.request("/health")["ok"], True)
        state = self.request("/agv/status")
        self.assertEqual(state["protocol_label"], "DRAFT")
        self.assertEqual(state["backend"], "test-recording")
        self.assertFalse(state["uart_open"])
        self.assertEqual((state["device"], state["baud"], state["format"]), ("/dev/ttyS4", 115200, "8N1"))
        self.assertEqual((state["tx_pin"], state["rx_pin"], state["flow_control"]), ("A21", "A22", "none"))
        self.assertEqual((state["tx_frames"], state["rx_bytes"], state["last_rx_hex"]), (0, 0, ""))
        self.assertIsNone(state["peer_ack"])
        self.assertIsInstance(state["timestamp"], float)
        self.assertEqual(self.transport.writes, [])

    def test_all_actions_seq_wrap_and_jsonl(self):
        self.server.agv.seq = 254
        replies = []
        for seq, action in zip((254, 255, 0, 1, 2, 3), ("forward", "backward", "left", "right", "stop", "estop")):
            event = self.request("/agv/command", {"action": action})
            replies.append(event)
            wire, encoded = agv_protocol.frame_for_action(action, seq).encode()
            self.assertEqual(self.transport.writes[-1], wire)
            self.assertEqual((event["seq"], event["action"], event["type"]), (seq, action, wire[4]))
            self.assertEqual(event["sent_hex"], encoded)
            self.assertEqual(event["backend"], "test-recording")
            self.assertEqual(event["protocol"], agv_protocol.PROTOCOL)
            self.assertIs(event["transport_ok"], True)
            self.assertEqual(event["rx_hex"], "")
            for key in ("wire_tx", "peer_received", "peer_ack", "vehicle_motion", "error"):
                self.assertIsNone(event[key])
            self.assertIsInstance(event["ts"], float)
        self.assertEqual(self.records(), replies)
        self.assertGreaterEqual(len(self.transport.timeouts), 6)
        self.assertTrue(all(0 < t <= 50 for t in self.transport.timeouts))
        state = self.request("/agv/status")
        self.assertEqual((state["tx_frames"], state["last_action"]), (6, "estop"))
        self.assertEqual(state["last_tx_hex"], replies[-1]["sent_hex"])
        self.assertEqual(state["rx_bytes"], 0)
        self.assertFalse(state["uart_open"])

    def test_uninterpreted_bytes_never_count_as_ack(self):
        self.transport.pending = b"\x00\xff"
        event = self.request("/agv/command", {"action": "stop"})
        self.assertEqual(event["rx_hex"], "00FF")
        self.assertIsNone(event["peer_ack"])
        self.assertEqual(self.records()[0], event)
        self.transport.pending = b"\x0a"
        state = self.request("/agv/status")
        self.assertEqual((state["rx_bytes"], state["last_rx_hex"]), (3, "0A"))
        self.assertIsNone(state["peer_ack"])

    def test_invalid_input_never_calls_write(self):
        for bad in (b"{", b"null", b'{"action":"stop","action":"forward"}',
                    {}, [], {"action": "spin"}, {"action": []},
                    {"action": "forward", "repeat": 2}, {"action": "stop", "seq": 42}):
            with self.subTest(body=bad):
                result = self.request("/agv/command", bad, status=400)
                self.assertEqual(result["backend"], "test-recording")
                self.assertFalse(result["transport_ok"])
        self.assertEqual(self.transport.writes, [])
        self.assertEqual(self.server.agv.seq, 0)
        self.assertFalse(self.log.exists())

    def test_short_write_and_error_code(self):
        for count in (6, -1):
            self.transport.write_count = count
            result = self.request("/agv/command", {"action": "stop"}, status=503)
            self.assertFalse(result["transport_ok"])
            self.assertTrue(result["error"])
            self.assertEqual(result["sent_hex"], "")
            self.assertEqual(len(result["frame_hex"]), 34)
            self.assertIsNone(result["peer_ack"])
            self.assertEqual(self.records()[-1], result)
        self.assertEqual(self.request("/agv/status")["tx_frames"], 0)

    def test_device_open_failure_is_not_silence_from_peer(self):
        with patch.object(self.server.agv, "_open", side_effect=OSError("device unavailable")):
            result = self.request("/agv/command", {"action": "stop"}, status=503)
        self.assertIn("device unavailable", result["error"])
        self.assertFalse(result["transport_ok"])
        self.assertEqual(result["backend"], "test-recording")
        self.assertIsNone(result["peer_ack"])
        self.assertEqual(self.transport.writes, [])
        self.assertEqual(self.records(), [result])
        state = self.request("/agv/status")
        self.assertFalse(state["uart_open"])
        self.assertEqual(state["error"], result["error"])

    def test_rx_failure_preserves_successful_write(self):
        self.transport.read_error = True
        result = self.request("/agv/command", {"action": "stop"}, status=503)
        self.assertIs(result["transport_ok"], True)
        self.assertIn("RX", result["error"])
        self.assertEqual(self.records()[0], result)
        self.assertIsNone(result["peer_ack"])
        self.assertEqual(self.request("/agv/status")["tx_frames"], 1)

    def test_auth_covers_commands_and_status(self):
        token = secrets.token_urlsafe(12)
        with patch.object(tools_server, "TOKEN", token):
            self.request("/agv/command", {"action": "forward"}, status=401)
            self.request("/agv/status", status=401)
            self.request("/agv/release", {}, status=401)
            self.assertIs(self.request("/health")["ok"], True)
            self.request("/agv/status", headers={"X-Auth": token})
        self.assertEqual(self.transport.writes, [])

    def test_auxiliary_tools_without_maix(self):
        self.assertIsInstance(self.request("/sysinfo", {}), dict)
        self.request("/unknown", {}, status=404, text=True)
        self.assertIn("未开启", self.request("/exec", {"cmd": "unused"}, text=True))
        with patch.dict(sys.modules, {"maix": None}), patch.object(tools_server, "BUSY_FILE", str(self.log)):
            error = self.request("/photo", {}, status=500, text=True)
            self.assertIn("maix", error)
