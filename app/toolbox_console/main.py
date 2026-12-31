#!/usr/bin/env python3
"""640×480 MaixPy AGV console. Commands use the local HTTP service."""
import http.client
import json
import os
import sys
import threading
import time
import traceback

PORT = int(os.getenv("PORT", "8000"))
TOKEN = os.getenv("TOOLS_TOKEN", "").strip()
HTTP_TIMEOUT = 0.20
REPEAT = 0.15
TOUCH_LEASE = 0.30
LABELS = {"forward": "前进", "backward": "后退", "left": "左转",
          "right": "右转", "stop": "停止", "estop": "急停"}
BUTTONS = {
    "forward": (156, 158, 132, 62),
    "left": (16, 228, 132, 62),
    "stop": (156, 228, 132, 62),
    "right": (296, 228, 132, 62),
    "backward": (156, 298, 132, 62),
    "estop": (446, 158, 178, 202),
}


def hit_test(x, y):
    for action, (left, top, width, height) in BUTTONS.items():
        if left <= x < left + width and top <= y < top + height:
            return action
    return None


def request_agv(job):
    """Short bounded calls, never retried by the HTTP client."""
    status = job == "status"
    headers = {"Content-Type": "application/json"}
    if TOKEN:
        headers["X-Auth"] = TOKEN
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=HTTP_TIMEOUT)
    try:
        if status:
            conn.request("GET", "/agv/status", headers=headers)
        elif job == "release":
            conn.request("POST", "/agv/release", "{}", headers)
        else:
            conn.request("POST", "/agv/command", json.dumps({"action": job}), headers)
        response = conn.getresponse()
        data = json.loads(response.read())
        if response.status != 200:
            raise OSError("HTTP %s: %s" % (response.status, data.get("error", "请求失败")))
        if data.get("backend") != "posix-termios" or data.get("protocol_label") != "DRAFT":
            raise ValueError("后端或草案标记不匹配: %s" % data.get("backend"))
        if job not in ("status", "release") and (data.get("transport_ok") is not True or data.get("action") != job):
            raise OSError(data.get("error") or "未确认本机写入")
        return data
    finally:
        conn.close()


class Controls:
    """One live touch, one priority slot for braking, no queue of directions."""

    def __init__(self):
        self.wake = threading.Condition()
        self.held = self.pending = self.contact = None
        self.down = self.closing = False
        self.deadline = self.repeat_at = self.poll_at = 0.0
        self.state = {}
        self.fault = ""

    def _brake(self, action="stop"):
        self.held = None
        if self.pending != "estop":
            self.pending = action
        self.wake.notify()

    def touch(self, x, y, pressed, now):
        target = hit_test(x, y) if pressed else None
        with self.wake:
            if pressed and self.contact == "estop":
                return  # do not downgrade an emergency press by dragging onto stop
            if target == "estop" and self.contact != "estop":
                self._brake("estop")
            elif target == "stop" and self.contact != "stop":
                self._brake()
            elif self.held and target != self.held:
                self._brake()  # release, drag off, or slide between directions
            elif pressed and not self.down and target and not self.pending:
                self.held = target
                self.fault = ""
                self.repeat_at = now
                self.wake.notify()
            if self.held:
                self.deadline = now + TOUCH_LEASE
            self.down, self.contact = bool(pressed), target

    def finish(self, error=""):
        with self.wake:
            if self.held:
                self._brake()
            self.closing = True
            if error:
                self.fault = error
            self.wake.notify()

    def _next(self, now):
        if self.held and now >= self.deadline:
            self.fault = "触摸采样中断，尝试停止"
            self._brake()
        if self.pending:
            job, self.pending = self.pending, None
            return job
        if self.closing:
            return None
        if now >= self.poll_at:
            self.poll_at = now + 1
            return "status"
        if self.held and now >= self.repeat_at:
            self.repeat_at = now + REPEAT
            return self.held
        return None

    def run(self):
        while True:
            with self.wake:
                job = self._next(time.monotonic())
                if not job:
                    if self.closing:
                        return
                    self.wake.wait(0.02)
                    continue
            # Never hold the touch lock during network I/O.
            try:
                data = request_agv(job)
                with self.wake:
                    if job == "status":
                        self.state = data
                        if data.get("error") and self.held:
                            self._brake()
                            self.fault = data["error"]
                    else:
                        self.state.update(data, last_action=job, last_tx_hex=data["sent_hex"])
                        if data.get("rx_hex"):
                            self.state["last_rx_hex"] = data["rx_hex"]
            except Exception as exc:
                with self.wake:
                    self.state.update(peer_ack=None, transport_ok=False)
                    message = "%s: %s" % (job, exc)
                    if self.held or job not in ("status", "stop", "estop"):
                        self._brake()
                    if not self.fault or job == "estop":
                        self.fault = message
                    elif job == "stop":
                        self.fault = "停止请求失败: %s" % exc

    def snapshot(self):
        with self.wake:
            active = self.contact if self.contact in ("stop", "estop") else self.held
            return self.state.copy(), active, self.fault


FONT_PATH = "/maixapp/share/font/sans.ttf"
SMALL, BODY, MEDIUM, LARGE = "sans13", "sans15", "sans20", "sans26"
FONTS = {SMALL: 13, BODY: 15, MEDIUM: 20, LARGE: 26}


def load_fonts(image):
    for name, size in FONTS.items():
        image.load_font(name, FONT_PATH, size=size)


class Palette:
    def __init__(self, image):
        rgb = image.Color.from_rgb
        self.bg = rgb(12, 18, 26)
        self.panel = rgb(23, 33, 46)
        self.key = rgb(32, 52, 72)
        self.line = rgb(54, 78, 101)
        self.text = rgb(235, 242, 250)
        self.dim = rgb(161, 181, 200)
        self.blue = rgb(108, 200, 255)
        self.amber = rgb(255, 193, 88)
        self.red = rgb(255, 120, 113)
        self.danger = rgb(150, 35, 48)


def spaced_hex(value, limit=17):
    if not value:
        return "--"
    pairs = [value[i:i + 2] for i in range(0, min(len(value), 2 * limit), 2)]
    return " ".join(pairs) + (" ..." if len(value) > 2 * limit else "")


def link_label(state, fault):
    label = "UART%s %s" % (state.get("uart_id", "?"), state.get("device", "--"))
    if fault or state.get("error"):
        return label + "  错误"
    if not state:
        return label + "  查询中"
    return label + ("  本机已打开" if state.get("uart_open") else "  未打开")


def ack_label(state):
    ack = state.get("peer_ack")
    if not ack:
        return "NO PEER ACK"
    return "ACK %s seq=%s count=%s" % ("OK" if ack["acceptance"] else "REJECTED",
                                       ack["seq"], ack["rx_ok_count"])


def render(image, pal, state, active=None, fault=""):
    canvas = image.Image(640, 480, image.Format.FMT_RGB888)

    def rect(x, y, w, h, color, thickness=-1):
        canvas.draw_rect(x, y, w, h, color, thickness=thickness)

    def text(x, y, value, color, font=BODY, align="left", limit=None):
        value = str(value).replace("\n", " ")
        width = image.string_size(value, font=font)[0]
        if limit and width > limit:
            value = value[:limit]
            while value and image.string_size(value + "...", font=font)[0] > limit:
                value = value[:-1]
            value += "..."
            width = image.string_size(value, font=font)[0]
        if align == "right":
            x -= width
        elif align == "center":
            x -= width // 2
        canvas.draw_string(int(x), y, value, color=color, font=font, wrap=False)

    rect(0, 0, 640, 480, pal.bg)
    rect(16, 12, 4, 26, pal.blue)
    text(30, 5, "AGV 串口控制台", pal.text, LARGE)
    text(624, 15, "PineCAM-AGV v1 DRAFT（项目草案）", pal.dim, BODY, "right")
    error = fault or state.get("error")
    rect(16, 51, 608, 73, pal.panel)
    text(30, 56, link_label(state, fault), pal.red if error else pal.blue, BODY, limit=268)
    accepted = (state.get("peer_ack") or {}).get("acceptance")
    text(610, 56, ack_label(state), pal.blue if accepted else pal.amber, BODY, "right", 310)
    device = "%s  8N1   TX %s   RX %s" % (state.get("baud", "--"), state.get("tx_pin", "--"),
                                         state.get("rx_pin", "--"))
    text(30, 93, device, pal.dim, limit=305)
    counts = "TX  %s 帧     RX  %s B" % (state.get("tx_frames", "--"), state.get("rx_bytes", "--"))
    text(610, 93, counts, pal.text, BODY, "right", 260)
    if error:
        text(16, 129, error, pal.red, BODY, limit=608)
    else:
        text(16, 129, "按住方向发送  /  松手停止", pal.dim)
        text(624, 129, "最近写入  ·  " + LABELS.get(state.get("last_action"), "--"), pal.text, BODY, "right")

    for name, (x, y, w, h) in BUTTONS.items():
        down = name == active
        if name == "estop":
            rect(x, y, w, h, pal.red if down else pal.danger)
            rect(x, y, w, h, pal.red, 2)
            col = pal.bg if down else pal.text
            canvas.draw_circle(x + w // 2, y + 57, 27, col, thickness=3)
            rect(x + w // 2 - 13, y + 53, 26, 8, col)
            text(x + w // 2, y + 94, LABELS[name], col, LARGE, "center")
            text(x + w // 2, y + 143, "E-STOP", col, BODY, "center")
        else:
            stop = name == "stop"
            rect(x, y, w, h, pal.blue if down else pal.amber if stop else pal.key)
            if not down and not stop:
                rect(x, y, w, h, pal.line, 1)
            text(x + w // 2, y + 16, LABELS[name], pal.bg if down or stop else pal.text,
                 MEDIUM, "center")

    rect(16, 373, 608, 66, pal.panel)
    text(28, 380, "TX", pal.blue)
    text(65, 380, spaced_hex(state.get("last_tx_hex")), pal.text, SMALL)
    text(28, 408, "RX", pal.amber)
    text(65, 408, spaced_hex(state.get("last_rx_hex")), pal.dim, SMALL, limit=545)
    if accepted is True:
        note = "本机写入  /  对端已确认"
    elif accepted is False:
        note = "本机写入  /  对端已拒绝"
    elif state.get("transport_ok"):
        note = "本机写入  /  无有效回执"
    else:
        note = "本机写入未确认"
    note += "  /  车辆动作未验证"
    text(16, 448, note, pal.dim, SMALL)
    text(624, 448, time.strftime("%H:%M:%S"), pal.dim, SMALL, "right")
    return canvas


def run_gui():
    from maix import app, comm, display, image, touchscreen
    # MaixPy imports start a UART reader in this process. Release it before polling.
    comm.rm_default_comm_listener()
    disp = display.Display()
    ts = touchscreen.TouchScreen()
    load_fonts(image)
    pal = Palette(image)
    controls = Controls()
    worker = threading.Thread(target=controls.run, daemon=True)
    worker.start()
    previous = None
    redraw_at = 0
    try:
        while not app.need_exit():
            now = time.monotonic()
            try:
                x, y, pressed = ts.read()
                controls.touch(x, y, pressed, now)
            except Exception as exc:
                controls.finish("触摸错误: %s" % exc)
                disp.show(render(image, pal, *controls.snapshot()))
                while not app.need_exit():
                    time.sleep(0.05)
                break
            snapshot = controls.snapshot()
            if snapshot != previous or now >= redraw_at:
                disp.show(render(image, pal, *snapshot))
                previous, redraw_at = snapshot, now + 1
            time.sleep(0.015)
    finally:
        controls.finish()
        worker.join(1.5)
        # Return UART4 to the desktop after the last brake, without sending again.
        if not worker.is_alive():
            try:
                request_agv("release")
            except Exception as exc:
                print("UART release: %s" % exc, flush=True)


def main():
    if "--shot" in sys.argv:
        from maix import comm, image
        comm.rm_default_comm_listener()
        load_fonts(image)
        index = sys.argv.index("--shot") + 1
        path = sys.argv[index] if index < len(sys.argv) else "/root/pineacam/logs/toolbox-console.png"
        # A screenshot reads status only; it never starts the touch/command worker.
        try:
            state, fault = request_agv("status"), ""
        except Exception as exc:
            state, fault = {}, str(exc)
        render(image, Palette(image), state, fault=fault).save(path)
        print("saved %s" % path)
    else:
        run_gui()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
