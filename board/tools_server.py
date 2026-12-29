#!/usr/bin/env python3
"""CPM Harness 的 HTTP 自定义工具服务（跑在板上，默认 127.0.0.1:8000）。

Harness 把模型生成的参数以 JSON POST 过来，响应正文回填给模型，所以
正文用一两句中文（方便 o5 直接口播），错误也用中文短句。

用法：
  python3 tools_server.py                 # 前台跑，Ctrl-C 退出
  PORT=8123 python3 tools_server.py       # 换端口
  TOOLS_TOKEN=abc python3 tools_server.py # 要求请求头 X-Auth: abc
  SERVO_DRYRUN=1 python3 tools_server.py  # 不动硬件，只回执（先验证链路用）
"""
import json
import os
import subprocess
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

BUSY_FILE = "/maixapp/modelbest/run/busy"
SHOT_DIR = "/root/pineacam/shots"
PORT = int(os.environ.get("PORT", "8000"))
HOST = os.environ.get("HOST", "127.0.0.1")
TOKEN = os.environ.get("TOOLS_TOKEN", "").strip()
DRYRUN = os.environ.get("SERVO_DRYRUN", "0") == "1"

# 舵机走 MaixPy 4.x 的写法：先 pinmap 做引脚复用，再 pwm.PWM(id, freq, duty, enable)。
# duty 单位是百分比。MaixCAM2 官方舵机示例用 A31 / PWM7；默认 4 个 PWM 可用，
# PWM6 与 A30、照明 LED 三者互斥（照明灯占了 PWM6），换脚要避开。
SERVO_PIN = os.environ.get("SERVO_PIN", "A31")
SERVO_PWM_ID = int(os.environ.get("SERVO_PWM_ID", "7"))
SERVO_HZ = int(os.environ.get("SERVO_HZ", "50"))
SERVO_MIN_DUTY = float(os.environ.get("SERVO_MIN_DUTY", "2.5"))    # 0.5ms / 20ms
SERVO_MAX_DUTY = float(os.environ.get("SERVO_MAX_DUTY", "12.5"))   # 2.5ms / 20ms

_pwm = None


def log(msg):
    print("%s %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


def get_pwm():
    global _pwm
    if _pwm is not None:
        return _pwm
    from maix import pinmap, pwm as maix_pwm, err
    err.check_raise(pinmap.set_pin_function(SERVO_PIN, "PWM%d" % SERVO_PWM_ID),
                    "设置引脚复用失败：%s -> PWM%d" % (SERVO_PIN, SERVO_PWM_ID))
    _pwm = maix_pwm.PWM(SERVO_PWM_ID, freq=SERVO_HZ, duty=0, enable=True)
    return _pwm


def set_servo(angle):
    angle = max(0.0, min(180.0, float(angle)))
    duty = (SERVO_MAX_DUTY - SERVO_MIN_DUTY) * angle / 180.0 + SERVO_MIN_DUTY
    if DRYRUN:
        return "（演练）本应把舵机转到 %d 度，duty=%.2f%%" % (angle, duty)
    p = get_pwm()
    p.duty(duty)
    return "已把舵机转到 %d 度" % angle


def take_photo(tag="harness"):
    if os.path.exists(BUSY_FILE):
        return "摄像头正被别的应用占用，先回首页退出那个应用再试。"
    os.makedirs(SHOT_DIR, exist_ok=True)
    from maix import camera
    cam = camera.Camera(640, 480)
    try:
        frame = cam.read()
        name = time.strftime("%Y%m%d-%H%M%S") + "-" + str(tag)[:16] + ".jpg"
        path = os.path.join(SHOT_DIR, name)
        frame.save(path, quality=90)
    finally:
        cam.close()
    return "拍好了，存在 %s" % path


def sysinfo():
    info = {}
    try:
        with open("/proc/uptime") as f:
            info["uptime_s"] = int(float(f.read().split()[0]))
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable"):
                    info["mem_available_mb"] = int(line.split()[1]) // 1024
                    break
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            info["soc_temp_c"] = round(int(f.read().strip()) / 1000.0, 1)
    except Exception:
        info["note"] = "部分指标读不到"
    try:
        info["load"] = os.getloadavg()
    except Exception:
        pass
    return info


ROUTES = {}


def route(path):
    def deco(fn):
        ROUTES[path] = fn
        return fn
    return deco


@route("/servo")
def h_servo(body, query):
    return set_servo(body.get("angle", 90))


@route("/photo")
def h_photo(body, query):
    return take_photo(body.get("tag", "harness"))


@route("/sysinfo")
def h_sysinfo(body, query):
    return json.dumps(sysinfo(), ensure_ascii=False)


@route("/health")
def h_health(body, query):
    return json.dumps({"ok": True, "ts": int(time.time())}, ensure_ascii=False)


@route("/exec")
def h_exec(body, query):
    cmd = str(body.get("cmd", "")).strip()
    if not cmd:
        return "没有收到命令"
    if not os.environ.get("ALLOW_EXEC") == "1":
        return "执行类工具未开启（启动时加 ALLOW_EXEC=1 才生效）"
    out = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=20)
    text = (out.stdout or out.stderr or "").strip()
    return text[:1500] or "命令已执行，没有输出"


class Handler(BaseHTTPRequestHandler):
    server_version = "pineacam-tools/1.0"

    def _send(self, code, text):
        raw = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/health":
            return self._send(200, ROUTES["/health"]({}, ""))
        names = ", ".join(sorted(ROUTES))
        self._send(200, "pineacam tools 就绪。POST 到：" + names)

    def do_POST(self):
        path = self.path.split("?")[0]
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if TOKEN and self.headers.get("X-Auth") != TOKEN:
            return self._send(401, "鉴权失败：请求头 X-Auth 不匹配")
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
            if not isinstance(body, dict):
                body = {"value": body}
        except Exception:
            return self._send(400, "请求体不是合法 JSON")
        fn = ROUTES.get(path)
        if fn is None:
            return self._send(404, "没有这个工具：" + path + "，可用：" + ", ".join(sorted(ROUTES)))
        try:
            text = fn(body, "")
            log("%s %s -> %s" % (path, json.dumps(body, ensure_ascii=False), str(text)[:80]))
            return self._send(200, str(text))
        except Exception:
            err = traceback.format_exc(limit=3)
            log(err)
            return self._send(500, "工具执行出错：" + err.splitlines()[-1][:200])

    def log_message(self, fmt, *args):
        pass


def main():
    # MaixPy initialises signal handlers; PWM/camera calls must stay on the main thread.
    srv = HTTPServer((HOST, PORT), Handler)
    log("pineacam tools 监听 http://%s:%d  dryrun=%s token=%s" %
        (HOST, PORT, DRYRUN, "有" if TOKEN else "无"))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
