#!/usr/bin/env python3
"""PineaCam Toolbox Console: 640x480 on-board dashboard for the local HTTP tools."""

import json
import os
import re
import sys
import time
import traceback
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8000"
EVENT_LOG = "/root/pineacam/logs/tools.log"
FONT_PATH = "/maixapp/share/font/sans.ttf"
F_SMALL, F_BODY, F_CARD, F_BIG = "sans13", "sans15", "sans18", "sans30"
FONTS = ((F_SMALL, 13), (F_BODY, 15), (F_CARD, 18), (F_BIG, 30))


class Palette:
    def __init__(self, image):
        self.bg = image.Color.from_rgb(14, 19, 23)
        self.surface = image.Color.from_rgb(24, 33, 40)
        self.border = image.Color.from_rgb(54, 70, 80)
        self.text = image.Color.from_rgb(240, 244, 238)
        self.dim = image.Color.from_rgb(153, 167, 172)
        self.amber = image.Color.from_rgb(248, 188, 82)
        self.mint = image.Color.from_rgb(84, 220, 170)
        self.blue = image.Color.from_rgb(105, 187, 255)
        self.coral = image.Color.from_rgb(255, 112, 102)


def load_fonts(image):
    for name, size in FONTS:
        try:
            image.load_font(name, FONT_PATH, size=size)
        except Exception:
            print("font failed %s: %s" % (name, traceback.format_exc(limit=1)))


def text_width(text, size):
    return sum(size * (1.08 if ord(ch) > 0x2E7F else 0.55) for ch in str(text))


def fit(text, size, px):
    text = str(text)
    if text_width(text, size) <= px:
        return text
    n = len(text)
    while n > 0 and text_width(text[:n] + "..", size) > px:
        n -= 1
    return text[:n] + ".."


def put(img, pal, x, y, text, color=None, font=F_BODY):
    img.draw_string(int(x), int(y), str(text), color=color or pal.text, font=font, wrap=False)


def real_width(image, text, font):
    try:
        return int(image.string_size(str(text), font=font)[0])
    except Exception:
        return int(text_width(text, {"sans13": 13, "sans15": 15, "sans18": 18, "sans30": 30}.get(font, 15)))


def fmt_temp(value):
    return ("%.1f°C" % value) if isinstance(value, (int, float)) else "--"


def fmt_mem(value):
    return ("%d MB" % value) if isinstance(value, (int, float)) else "--"


def fmt_uptime(value):
    if not isinstance(value, (int, float)) or value < 0:
        return "--"
    seconds = int(value)
    hours, rest = divmod(seconds, 3600)
    minutes = rest // 60
    if hours:
        return "%dh %02dm" % (hours, minutes)
    return "%dm %02ds" % (minutes, rest % 60)


def fmt_load(value):
    return ("%.2f" % value[0]) if isinstance(value, list) and value and isinstance(value[0], (int, float)) else "--"


def last_tool_event(path=EVENT_LOG):
    try:
        with open(path, "rb") as handle:
            size = os.path.getsize(path)
            handle.seek(max(0, size - 4096))
            lines = handle.read().decode("utf-8", "replace").splitlines()
        for line in reversed(lines):
            match = re.match(r"^\s*\d{1,2}:\d{2}:\d{2}\s+(/.+)$", line)
            if match:
                return match.group(1).strip()
    except Exception:
        pass
    return "等待工具调用记录"


def _post_json(path, payload, timeout=2.0):
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def collect_data():
    data = {"online": False, "time": time.strftime("%H:%M:%S"), "temp": "--", "mem": "--",
            "uptime": "--", "load": "--", "event": last_tool_event()}
    try:
        with urllib.request.urlopen(BASE + "/health", timeout=1.5) as response:
            health = json.loads(response.read().decode("utf-8", "replace"))
        data["online"] = health.get("ok") is True
    except Exception:
        return data
    if not data["online"]:
        return data
    try:
        info = _post_json("/sysinfo", {})
        data["temp"] = fmt_temp(info.get("soc_temp_c"))
        data["mem"] = fmt_mem(info.get("mem_available_mb"))
        data["uptime"] = fmt_uptime(info.get("uptime_s"))
        data["load"] = fmt_load(info.get("load"))
    except Exception:
        pass
    return data


def render(image, pal, width, height, data):
    canvas = image.Image(width, height, image.Format.FMT_RGB888)
    canvas.draw_rect(0, 0, width, height, pal.bg, thickness=-1)

    canvas.draw_rect(20, 14, 5, 30, pal.amber, thickness=-1)
    put(canvas, pal, 36, 8, "松果 CAM 外设工具包", pal.text, F_BIG)
    mark = "PINEACAM TOOLBOX"
    put(canvas, pal, width - 20 - real_width(image, mark, F_SMALL), 19, mark, pal.dim, F_SMALL)
    canvas.draw_line(0, 54, width, 54, pal.border, 1)

    online_color = pal.mint if data["online"] else pal.coral
    canvas.draw_rect(20, 65, width - 40, 48, pal.surface, thickness=-1)
    canvas.draw_rect(20, 65, width - 40, 48, pal.border, thickness=1)
    canvas.draw_rect(20, 65, 5, 48, online_color, thickness=-1)
    canvas.draw_circle(43, 89, 5, online_color, thickness=-1)
    status = "AGENT TOOLS ONLINE" if data["online"] else "AGENT TOOLS OFFLINE"
    put(canvas, pal, 58, 75, status, online_color, F_CARD)
    right = "MiniCPM-o 5 · CPM Harness"
    put(canvas, pal, width - 34 - real_width(image, right, F_BODY), 80, right, pal.dim, F_BODY)

    metrics = [("SoC 温度", data["temp"], pal.amber), ("可用内存", data["mem"], pal.mint),
               ("运行时长", data["uptime"], pal.text), ("1 分钟负载", data["load"], pal.blue)]
    tile_w = (width - 40 - 30) // 4
    for index, (label, value, color) in enumerate(metrics):
        x = 20 + index * (tile_w + 10)
        canvas.draw_rect(x, 127, tile_w, 82, pal.surface, thickness=-1)
        canvas.draw_rect(x, 127, tile_w, 82, pal.border, thickness=1)
        put(canvas, pal, x + 12, 137, label, pal.dim, F_SMALL)
        put(canvas, pal, x + 12, 166, value, color, F_BIG)

    put(canvas, pal, 20, 221, "O5 可调用的三类工具 · 本机回环 HTTP", pal.dim, F_SMALL)
    tools = [("舵机控制", "/servo", "0–180° 角度映射", "50Hz PWM 输出", pal.amber),
             ("拍照存证", "/photo", "按标签保存 JPEG", "返回板端路径", pal.mint),
             ("板卡体检", "/sysinfo", "温度 / 内存 / 负载", "JSON 回填模型", pal.blue)]
    card_w, gap = 192, 12
    for index, (name, endpoint, line1, line2, color) in enumerate(tools):
        x = 20 + index * (card_w + gap)
        y = 244
        canvas.draw_rect(x, y, card_w, 102, pal.surface, thickness=-1)
        canvas.draw_rect(x, y, card_w, 102, pal.border, thickness=1)
        canvas.draw_rect(x, y, card_w, 4, color, thickness=-1)
        put(canvas, pal, x + 14, y + 16, name, pal.text, F_CARD)
        put(canvas, pal, x + card_w - 14 - real_width(image, endpoint, F_SMALL), y + 21, endpoint, color, F_SMALL)
        put(canvas, pal, x + 14, y + 49, line1, pal.text, F_BODY)
        put(canvas, pal, x + 14, y + 75, line2, pal.dim, F_SMALL)

    canvas.draw_rect(20, 358, width - 40, 54, pal.surface, thickness=-1)
    canvas.draw_rect(20, 358, width - 40, 54, pal.border, thickness=1)
    canvas.draw_rect(20, 358, 5, 54, online_color, thickness=-1)
    put(canvas, pal, 36, 366, "最近工具调用 · " + data["time"], pal.dim, F_SMALL)
    put(canvas, pal, 36, 386, fit(data["event"], 15, width - 80), pal.text, F_BODY)

    canvas.draw_rect(20, 422, width - 40, 36, pal.amber, thickness=-1)
    label = "点一下屏幕 · 立即刷新"
    put(canvas, pal, (width - real_width(image, label, F_CARD)) / 2, 428, label, pal.bg, F_CARD)
    foot = "每 1 秒自动刷新 · 本地服务 127.0.0.1:8000"
    put(canvas, pal, (width - real_width(image, foot, F_SMALL)) / 2, 463, foot, pal.dim, F_SMALL)
    return canvas


def run_gui():
    from maix import app, display, image, touchscreen
    disp = display.Display()
    width, height = disp.width(), disp.height()
    try:
        disp.set_backlight(85)
    except Exception:
        pass
    load_fonts(image)
    pal = Palette(image)
    ts = None
    try:
        ts = touchscreen.TouchScreen()
    except Exception:
        pass
    last = 0.0
    was_pressed = False
    while not app.need_exit():
        pressed = False
        if ts is not None:
            try:
                pos = ts.read()
                pressed = bool(pos and pos[2])
            except Exception:
                ts = None
        now = time.time()
        tapped = pressed and not was_pressed
        if tapped or now - last >= 1.0:
            canvas = render(image, pal, width, height, collect_data())
            disp.show(canvas)
            last = now
        was_pressed = pressed
        time.sleep(0.05)


def main():
    if "--shot" in sys.argv:
        from maix import image
        load_fonts(image)
        pal = Palette(image)
        index = sys.argv.index("--shot")
        path = sys.argv[index + 1] if index + 1 < len(sys.argv) else "/root/pineacam/logs/toolbox-console.png"
        canvas = render(image, pal, 640, 480, collect_data())
        canvas.save(path)
        print("saved %s" % path)
        return 0
    try:
        run_gui()
        return 0
    except Exception:
        print(traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())
