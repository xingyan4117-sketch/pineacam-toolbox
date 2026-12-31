"""Offline control sequencing and formatting. No MaixPy renderer or UART."""
import sys
import threading
import time
import unittest
from unittest.mock import Mock, patch

from app.toolbox_console import main as console


class ConsoleTest(unittest.TestCase):
    def setUp(self):
        self.pad = console.Controls()
        self.pad.poll_at = 1.0

    def take(self, now):
        with self.pad.wake:
            return self.pad._next(now)

    def test_status_and_frame_format(self):
        self.assertIn("未打开", console.link_label({"uart_open": False}, ""))
        self.assertIn("本机已打开", console.link_label({"uart_open": True}, ""))
        self.assertIn("错误", console.link_label({"uart_open": True}, "超时"))
        self.assertEqual(console.spaced_hex(""), "--")
        self.assertEqual(console.spaced_hex("AA00FF", 2), "AA 00 ...")
        self.assertEqual(len(console.spaced_hex("A5" * 17).split()), 17)

    def test_device_path_has_one_leading_slash(self):
        state = dict(uart_id=4, device="/dev/ttyS4", uart_open=True)
        self.assertTrue(console.link_label(state, "").startswith("UART4 /dev/ttyS4 "))

    def test_idle_status_and_stop_errors_never_queue_another_stop(self):
        for job in ("status", "stop"):
            pad = console.Controls()
            if job == "stop":
                pad.touch(220, 260, True, 0)
            def fail(action):
                pad.finish()
                raise TimeoutError("timeout")
            with patch.object(console, "request_agv", side_effect=fail) as request:
                pad.run()
            request.assert_called_once_with(job)
            self.assertIn("timeout", pad.fault)

    def test_gui_passes_all_buttons_through_and_releases_uart(self):
        for name, (x, y, w, h) in console.BUTTONS.items():
            with self.subTest(name=name):
                maix = Mock()
                maix.app.need_exit.side_effect = [False, True]
                maix.touchscreen.TouchScreen.return_value.read.return_value = (x+w//2, y+h//2, True)
                pad = console.Controls()
                pad.poll_at = float("inf")
                jobs = []

                def draw(*args):
                    with pad.wake:
                        jobs.append(pad._next(time.monotonic()))

                with patch.dict(sys.modules, {"maix": maix}), patch.object(console, "Controls", return_value=pad), \
                     patch.object(threading, "Thread") as worker, patch.object(console, "render", draw), \
                     patch.object(console, "request_agv") as request:
                    worker.return_value.is_alive.return_value = False
                    console.run_gui()
                maix.comm.rm_default_comm_listener.assert_called_once_with()
                self.assertEqual(jobs, [name])
                request.assert_called_once_with("release")

    def test_render_unlocked_controls_and_truthful_ack(self):
        for accepted, status, note in ((None, "NO PEER ACK", "无有效回执"),
                                       (False, "ACK REJECTED", "对端已拒绝"),
                                       (True, "ACK OK", "对端已确认")):
            image = Mock()
            image.string_size.return_value = (80, 16)
            ack = None if accepted is None else dict(acceptance=accepted, seq=1, rx_ok_count=2)
            canvas = console.render(image, console.Palette(image), dict(peer_ack=ack, transport_ok=True))
            labels = [c.args[2] for c in canvas.draw_string.call_args_list]
            self.assertTrue(set(console.LABELS.values()).issubset(labels))
            self.assertFalse(any("锁" in t or "仅授权" in t for t in labels))
            self.assertTrue(any(t.startswith(status) for t in labels))
            self.assertIn("本机写入  /  %s  /  车辆动作未验证" % note, labels)

    def test_button_centers_and_gaps(self):
        for x, y, expected in ((220, 180, "forward"), (220, 330, "backward"),
                               (80, 260, "left"), (360, 260, "right"),
                               (220, 260, "stop"), (540, 260, "estop"),
                               (150, 260, None), (624, 260, None), (220, 400, None)):
            self.assertEqual(console.hit_test(x, y), expected)

    def test_hold_release_and_heartbeat(self):
        self.pad.touch(220, 180, True, 0)
        self.assertEqual(self.take(0), "forward")
        self.assertIsNone(self.take(0.05))
        self.pad.touch(220, 180, True, 0.16)
        self.assertEqual(self.take(0.16), "forward")
        self.pad.touch(220, 180, False, 0.17)
        self.assertEqual(self.take(0.17), "stop")
        self.assertIsNone(self.take(0.5))
        self.assertEqual(self.take(1), "status")
        self.assertIsNone(self.take(1.5))
        self.assertEqual(self.take(2), "status")

    def test_tap_faster_than_worker_never_queues_a_late_direction(self):
        self.pad.touch(80, 260, True, 0)
        self.pad.touch(80, 260, False, 0.01)
        self.assertEqual(self.take(0.02), "stop")
        self.assertIsNone(self.take(0.4))

    def test_drag_to_another_direction_requires_fresh_press(self):
        self.pad.touch(80, 260, True, 0)
        self.assertEqual(self.take(0), "left")
        self.pad.touch(360, 260, True, 0.05)
        self.assertEqual(self.take(0.05), "stop")
        self.pad.touch(360, 260, True, 0.25)
        self.assertIsNone(self.take(0.25))
        self.pad.touch(360, 260, False, 0.3)
        self.pad.touch(360, 260, True, 0.4)
        self.assertEqual(self.take(0.4), "right")

    def test_estop_overrides_pending_stop_until_release(self):
        self.pad.touch(220, 330, True, 0)
        self.assertEqual(self.take(0), "backward")
        self.pad.touch(220, 260, True, 0.01)
        self.pad.touch(540, 260, True, 0.02)
        self.assertEqual(self.take(0.03), "estop")
        self.pad.touch(220, 260, True, 0.04)
        self.pad.touch(220, 260, False, 0.05)
        self.assertIsNone(self.take(0.2))

    def test_touch_loss_and_gui_exit_brake(self):
        self.pad.touch(220, 180, True, 0)
        self.assertEqual(self.take(0), "forward")
        self.assertEqual(self.take(0.31), "stop")
        self.assertTrue(self.pad.fault)
        self.pad.touch(0, 0, False, 0.32)
        self.pad.touch(220, 180, True, 0.33)
        self.assertEqual(self.take(0.33), "forward")
        self.pad.finish()
        self.assertEqual(self.take(0.34), "stop")
        self.assertIsNone(self.take(1))

    def test_timeout_stops_once_and_fault_remains_visible(self):
        self.pad.poll_at = time.monotonic() + 5
        self.pad.touch(220, 180, True, time.monotonic())
        jobs = []

        def fail(job):
            jobs.append(job)
            if job == "stop":
                self.pad.finish()
            raise TimeoutError("timeout")

        with patch.object(console, "request_agv", fail):
            self.pad.run()
        self.assertEqual(jobs, ["forward", "stop"])
        self.assertIn("timeout", self.pad.snapshot()[2])
        self.assertIsNone(self.pad.held)

    def test_estop_during_slow_http_preempts_timeout_fallback(self):
        self.pad.poll_at = time.monotonic() + 5
        self.pad.touch(360, 260, True, time.monotonic())
        started, resume = threading.Event(), threading.Event()
        jobs = []

        def record(job):
            jobs.append(job)
            if job == "right":
                started.set()
                resume.wait(1)
                raise TimeoutError("slow request")
            self.pad.finish()
            return {"backend": "test-recording", "sent_hex": "", "peer_ack": None}

        with patch.object(console, "request_agv", record):
            worker = threading.Thread(target=self.pad.run, daemon=True)
            worker.start()
            self.assertTrue(started.wait(1))
            self.pad.touch(540, 260, True, time.monotonic())
            resume.set()
            worker.join(1)
            self.assertFalse(worker.is_alive())
        self.assertEqual(jobs, ["right", "estop"])
        self.assertIn("slow request", self.pad.fault)
