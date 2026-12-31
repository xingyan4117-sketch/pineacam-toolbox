#!/usr/bin/env python3
"""板内单线程 HTTP 工具服务。AGV 路径不导入 MaixPy。"""
import json
import os
import subprocess
import select
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

if __package__:
    from . import agv_protocol
else:
    import agv_protocol

BUSY_FILE = "/maixapp/modelbest/run/busy"
SHOT_DIR = "/root/pineacam/shots"
PORT = int(os.environ.get("PORT", "8000"))
HOST = "127.0.0.1"
TOKEN = os.environ.get("TOOLS_TOKEN", "").strip()


def log(msg):
    print("%s %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


def check_owner(device, own_fd=None):
    # Linux deployment requires visibility into all /proc/*/fd directories.
    own = "/proc/%d/fd/%d" % (os.getpid(), own_fd) if own_fd is not None else None
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        folder = "/proc/%s/fd" % pid
        try:
            entries = os.listdir(folder)
        except FileNotFoundError:
            continue
        for entry in entries:
            try:
                path = folder + "/" + entry
                if path != own and os.readlink(path) == device:
                    raise OSError("%s in use by PID %s" % (device, pid))
            except FileNotFoundError:
                continue


class PosixPort:
    def __init__(self, device):
        import fcntl
        import termios as t
        check_owner(device)
        fd = os.open(device, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.ioctl(fd, t.TIOCEXCL)
            attrs = t.tcgetattr(fd)
            attrs[:6] = [0, 0, t.CS8 | t.CLOCAL | t.CREAD, 0, t.B115200, t.B115200]
            attrs[6][t.VMIN] = attrs[6][t.VTIME] = 0
            t.tcsetattr(fd, t.TCSANOW, attrs)
            # Discard pre-open diagnostics before the first request, never after TX.
            t.tcflush(fd, t.TCIFLUSH)
            self.device = device
            self.fd = fd
        except Exception:
            os.close(fd)
            raise

    def write(self, data):
        # A privileged launcher can reopen the device despite TIOCEXCL.
        check_owner(self.device, self.fd)
        return os.write(self.fd, data)

    def read(self, size, timeout):
        if timeout == 0:  # Status polling must not drain a new owner's bytes.
            check_owner(self.device, self.fd)
        if not select.select([self.fd], [], [], timeout / 1000)[0]:
            return b""
        data = os.read(self.fd, size)
        if not data:
            raise OSError("UART disconnected")
        return data

    def close(self):
        os.close(self.fd)


class AgvLink:
    """One owner per HTTPServer. Test injection is never selected by configuration."""

    def __init__(self, *, test_transport=None):
        port = os.getenv("AGV_UART_PORT", "4")
        if port not in ("2", "4"):
            raise ValueError("AGV_UART_PORT must be 2 or 4")
        self.uart_id = int(port)
        tx, rx = ("A21", "A22") if port == "4" else ("B0", "B1")
        self.config = dict(device="/dev/ttyS" + port, baud=115200, tx_pin=tx, rx_pin=rx,
                           tx_function="UART%s_TX" % port, rx_function="UART%s_RX" % port)
        for key, value in self.config.items():
            name = "AGV_UART_" + key.upper()
            if os.getenv(name, str(value)) != str(value):
                raise ValueError("%s must be %s for UART%s" % (name, value, port))
        self.previous = 0
        self.latest = {}
        self.log_path = os.getenv("AGV_LOG_PATH", "/root/pineacam/logs/agv.log")
        self.port = test_transport
        self.backend = "posix-termios" if test_transport is None else "test-recording"
        self.seq = self.tx_frames = self.rx_bytes = 0
        self.last_tx_hex = self.last_rx_hex = ""
        self.last_action = self.last_error = None

    def _open(self):
        if self.port is not None:
            return
        self.port = PosixPort(self.config["device"])

    def close(self):
        if self.port is not None and self.backend == "posix-termios":
            port, self.port = self.port, None
            try:
                port.close()
            except Exception as exc:
                log("UART close: %s" % exc)

    def _read(self, timeout_ms, size=64):
        raw = self.port.read(size, timeout_ms)
        if raw:
            self.rx_bytes += len(raw)
            self.last_rx_hex = raw.hex().upper()
            return self.last_rx_hex
        return ""

    def evidence(self):
        return dict(protocol=agv_protocol.PROTOCOL, protocol_label="DRAFT", backend=self.backend,
                    uart_id=self.uart_id, format="8N1", flow_control="none", **self.config,
                    ack_protocol=agv_protocol.ACK_PROTOCOL, rx_raw="", ack_error=None, wire_tx=None, peer_received=None, peer_ack=None, vehicle_motion=None)

    def status(self):
        # Poll for late bytes without opening a device or issuing a command.
        if self.port is not None:
            try:
                self._read(0)
            except Exception as exc:
                self.last_error = "UART RX: %s" % exc
                self.close()
        return dict(self.evidence(), **self.latest, timestamp=time.time(),
                    uart_open=self.backend == "posix-termios" and self.port is not None,
                    tx_frames=self.tx_frames, rx_bytes=self.rx_bytes, last_tx_hex=self.last_tx_hex,
                    last_rx_hex=self.last_rx_hex, last_action=self.last_action, error=self.last_error)

    def command(self, body):
        if not isinstance(body, dict) or set(body) != {"action"}:
            raise ValueError("请求体必须且只能包含 action")
        action = body["action"]
        frame = agv_protocol.frame_for_action(action, self.seq)
        wire, frame_hex = frame.encode()
        self.seq = agv_protocol.next_seq(self.seq)
        event = dict(self.evidence(), ts=time.time(), action=action, seq=frame.seq, type=frame.type,
                     frame_hex=frame_hex, sent_hex="", transport_ok=False, rx_hex="", error=None)
        try:
            self._open()
            count = self.port.write(wire)
            if count != len(wire):
                raise OSError("UART write: %s/%d" % (count, len(wire)))
            self.tx_frames += 1
            self.last_tx_hex, self.last_action = frame_hex, action
            event.update(transport_ok=True, sent_hex=frame_hex)
            deadline = time.monotonic() + 0.080
            while len(event["rx_raw"]) < 24:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                chunk = self._read(min(20, remaining * 1000), 64 - len(event["rx_raw"]) // 2)
                if not chunk:
                    continue
                event["rx_raw"] += chunk
                event["rx_hex"] = self.last_rx_hex = event["rx_raw"]
            try:
                ack = agv_protocol.parse_ack(bytes.fromhex(event["rx_raw"]), frame.seq,
                                             self.previous, action)
            except ValueError as exc:
                event["ack_error"] = str(exc)
            else:
                self.previous = ack["rx_ok_count"]
                event.update(peer_ack=ack, peer_received=True)
        except Exception as exc:
            stage = "RX" if event["transport_ok"] else "open/write"
            event["error"] = "UART %s: %s" % (stage, exc)
            event["ack_error"] = event["error"]
            self.close()
        self.latest = {k: event[k] for k in ("peer_ack", "peer_received", "ack_error", "rx_raw",
                                             "seq", "transport_ok")}
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.log_path)), exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        except OSError as exc:
            event["error"] = (event["error"] or "") + " agv.log: %s" % exc
            log(json.dumps(event, ensure_ascii=False))
        self.last_error = event["error"]
        return event


def take_photo(tag="harness"):
    if os.path.exists(BUSY_FILE):
        return "摄像头正被别的应用占用，先回首页退出那个应用再试。"
    from maix import camera
    os.makedirs(SHOT_DIR, exist_ok=True)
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


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("重复的 JSON 字段")
    return fields


class Handler(BaseHTTPRequestHandler):
    server_version = "pineacam-tools/1.0"

    def _send(self, code, text):
        is_json = isinstance(text, dict)
        if is_json:
            text = json.dumps(text, ensure_ascii=False)
        raw = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ("application/json" if is_json else "text/plain") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _error(self, code, message):
        result = {"error": message}
        if self.path.startswith("/agv/"):
            result.update(self.server.agv.evidence(), transport_ok=False)
        self._send(code, result)

    def _authorized(self):
        if TOKEN and self.headers.get("X-Auth") != TOKEN:
            self._error(401, "鉴权失败：请求头 X-Auth 不匹配")
            return False
        return True

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/health":
            return self._send(200, ROUTES["/health"]({}, ""))
        if path == "/agv/status":
            if self._authorized():
                self._send(200, self.server.agv.status())
            return
        self._send(404, "没有这个 GET 工具")

    def do_POST(self):
        path = self.path.split("?")[0]
        if not self._authorized():
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 <= length <= 65536:
                raise ValueError("invalid length")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("incomplete body")
            body = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields) if raw else {}
        except ValueError:
            return self._error(400, "无效 JSON、字段重复或长度无效")
        if path == "/agv/release":
            if body != {}:
                return self._error(400, "释放串口只接受空对象")
            self.server.agv.close()
            return self._send(200, self.server.agv.status())
        if path == "/agv/command":
            link = self.server.agv
            try:
                result = link.command(body)
            except ValueError as exc:
                return self._error(400, str(exc))
            log("%s %s #%d %s" % (path, result["action"], result["seq"], result["error"] or link.backend))
            return self._send(503 if result["error"] else 200, result)
        if not isinstance(body, dict):
            return self._send(400, {"error": "请求体必须为 JSON 对象"})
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


def make_server(port=PORT, *, test_transport=None):
    link = AgvLink(test_transport=test_transport)
    srv = HTTPServer((HOST, port), Handler)
    srv.agv = link
    return srv


def main():
    srv = make_server()
    log("pineacam tools 监听 http://%s:%d  token=%s" % (HOST, PORT, "有" if TOKEN else "无"))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.agv.close()
        srv.server_close()


if __name__ == "__main__":
    main()
