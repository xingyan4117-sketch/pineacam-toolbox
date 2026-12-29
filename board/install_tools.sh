#!/bin/bash
# 在板上安装/管理 HTTP 自定义工具服务。由 deploy.ps1 推到 /root/pineacam/ 后执行。
#   bash install_tools.sh install   安装并启动（有 systemd 用 systemd，否则 nohup）
#   bash install_tools.sh start|stop|status|logs|uninstall
set -euo pipefail

ROOT=/root/pineacam
BIN="$ROOT/bin"
LOGS="$ROOT/logs"
SHOTS="$ROOT/shots"
PIDF="$ROOT/tools.pid"
UNIT=/etc/systemd/system/pineacam-tools.service
PORT="${PORT:-8000}"

mkdir -p "$BIN" "$LOGS" "$SHOTS"

have_systemd() { command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; }

verify() {
  sleep 1
  python3 - "$PORT" <<'PY'
import json, sys, urllib.request
port = sys.argv[1]
try:
    with urllib.request.urlopen("http://127.0.0.1:%s/health" % port, timeout=5) as r:
        print("health:", r.read().decode())
except Exception as e:
    print("health 失败:", e)
    sys.exit(1)
PY
}

do_install() {
  if have_systemd; then
    cat > "$UNIT" <<EOF
[Unit]
Description=pineacam harness tools
After=network.target

[Service]
Type=simple
WorkingDirectory=$BIN
Environment=PORT=$PORT
Environment=LD_LIBRARY_PATH=/usr/local/lib:/usr/lib:/opt/lib:/opt/usr/lib:/soc/lib
ExecStart=/usr/bin/python3 $BIN/tools_server.py
Restart=always
RestartSec=3
StandardOutput=append:$LOGS/tools.log
StandardError=append:$LOGS/tools.log

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload
    systemctl enable --now pineacam-tools.service
    echo "已用 systemd 启动：systemctl status pineacam-tools"
  else
    if [ -f "$PIDF" ] && kill -0 "$(cat "$PIDF")" 2>/dev/null; then
      echo "已在运行 pid=$(cat "$PIDF")"
    else
      cd "$BIN"
      PORT="$PORT" nohup python3 "$BIN/tools_server.py" >> "$LOGS/tools.log" 2>&1 &
      echo $! > "$PIDF"
      echo "已用 nohup 启动 pid=$(cat "$PIDF")"
    fi
  fi
  verify
}

do_stop() {
  if have_systemd && systemctl list-unit-files | grep -q pineacam-tools; then
    systemctl stop pineacam-tools.service || true
  fi
  if [ -f "$PIDF" ]; then
    kill "$(cat "$PIDF")" 2>/dev/null || true
    rm -f "$PIDF"
  fi
  echo "已停止"
}

do_status() {
  echo "== 监听 =="
  (ss -lntp 2>/dev/null || netstat -lntp 2>/dev/null) | grep -E ":$PORT\b" || echo "端口 $PORT 无监听"
  echo "== 日志尾部 =="
  tail -n 15 "$LOGS/tools.log" 2>/dev/null || echo "暂无日志"
  verify || true
}

case "${1:-install}" in
  install)   do_install ;;
  start)     do_install ;;
  stop)      do_stop ;;
  status)    do_status ;;
  logs)      tail -f "$LOGS/tools.log" ;;
  uninstall)
    do_stop
    if have_systemd; then
      systemctl disable pineacam-tools.service 2>/dev/null || true
      rm -f "$UNIT"; systemctl daemon-reload || true
    fi
    echo "已卸载（$ROOT 下的文件保留）"
    ;;
  *) echo "用法: bash install_tools.sh {install|start|stop|status|logs|uninstall}"; exit 2 ;;
esac
