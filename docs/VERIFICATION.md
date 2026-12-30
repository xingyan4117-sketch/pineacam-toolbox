# PineCAM-AGV v1 DRAFT（项目草案） · 验证记录

2026-12-29，第 3 阶段。PineCAM 真机仅发送一次 `stop`。MC02 未接通，未修改其固件，未做端到端验收。

## 依据与缺口

Sipeed [MaixPy 串口教程](https://wiki.sipeed.com/maixpy/doc/zh/peripheral/uart.html) 的 MaixCAM2 UART2 表与示例对应 B0 TX、B1 RX、`/dev/ttyS2`；串口参数和电平说明支持 115200 8N1、3.3 V TTL。[UART API](https://wiki.sipeed.com/maixpy/api/maix/peripheral/uart.html) 给出无硬件流控等构造默认值、`write()` 返回发送长度及 `read()` 超时语义。

待实物核对的建议接线：PineCAM B0（U2T）→ MC02 USART1 PA10 RX；PineCAM B1（U2R）← PA09 TX；GND 共地。两板 5V/VCC 不互连，不接 SBUS，不接 RS485。引脚映射资料不能证明这套线已接通。

依据已验收的第 1 阶段资料核对，AGV 设计规范 §5.1 给出了上位机自定义帧意图。[17 字节格式和动作表](../README.md#下行帧--固定-17-字节) 是项目草案。MC02 手册没有这套 AGV 帧或 ACK；当前固件仅有 SBUS 旧电机路径，没有草案接收、解析或回执实现。对端接收、回执、电机反馈和实物动作是独立的硬缺口。

## 验收分层

| 层次 | 本阶段结论 | 能支持该结论的证据或待补证据 |
|---|---|---|
| 软件构帧 | 离线通过 | 固定向量、字段解包、独立 CRC 复算、异常输入拒绝 |
| 主机 HTTP 与触摸控制 | 离线通过 | `test-recording` 记录调用和 JSONL，控制逻辑单测；没有硬件回环或 ACK 模拟 |
| PineCAM 真机 UART 写入 | 本机通过 | `maix-uart` 完整写入 17 字节，UART2 内核 TX +17，RX +0 |
| TX 引脚实际波形与字节 | 未验证 | 需独立采集 TX、核对 115200 8N1、字节和 CRC；本机计数或写成功不足以证明 |
| MC02 收到并接受帧 | 未验证，缺接收实现 | 需对端独立接收和校验记录，与发送 seq、字节对应 |
| MC02 回执 | 未定义、未验证 | 需先定义并实现上行，再验证独立回执。现有 `peer_ack=null`；原始 RX 字节不视为 ACK |
| 电机反馈、实物动作 | 均未验证 | 分别需电机侧反馈记录、可关联命令与动作的现场实测；无停车或急停效果证据 |
| 新版控制台 | 真机渲染通过 | MaixPy 截图；未测触摸或交互延迟 |
| o5 | 配置核对通过 | 未运行模型，未验证 Function Call |

## 第 2 阶段离线复核

仓库根目录，Windows / Python 3.12.14，运行 `python -m unittest`：

```text
Ran 25 tests in 0.604s

OK
```

- `tests/test_agv_protocol.py`：ASCII `123456789` 的 CRC-16/CCITT-FALSE 为 `0x29B1`；用 `binascii.crc_hqx` 独立复算偏移 2…13。`forward`、seq=0 的软件结果为 `A55A010001960000000000000600ABF45A`，校验字节 `AB F4`。覆盖六动作、负数小端、字段边界与序号回绕。
- `tests/test_agv_server.py`：在主机临时端口运行单线程 HTTP 服务，显式注入 `test-recording`。核对授权、错误请求零写入、JSONL 全帧、无回执、原始字节不算 ACK、打开失败、短写、读取失败及辅助工具。正常测试写入只进入测试记录器，`uart_open=false`。
- `tests/test_console_format.py`：坐标命中、长按与短按、松手、拖出、急停抢占、超时补停、触摸采样中断和退出。没有生成截图，也没有测量真机触摸延迟。
- `tests/test_merge_config.py`：临时配置的复制、合并、去重、备份及 `agv_command` 的参数和前后台声明；不访问板上配置。

## 第 3 阶段 · PineCAM 真机发送（2026-12-29，板端 UTC+8）

`python -m unittest discover -s tests -v`：26 项通过（0.770 s），`git diff --check` 通过。23:42:04 核对 `/boot/ver` 为 `maixcam2-2026-11-20-maixpy-v4.12.6`，两个服务 active，`/root/pineacam/logs/agv.log` 不存在。原服务、片段、合并脚本、整份 o5 配置、应用目录及应用索引备份在板端私有目录 `/root/pineacam-backup-20261229-234221/`。

经 SSH 把 `tools_server.py`、`agv_protocol.py` 放入 `/root/pineacam/bin/`，片段和合并脚本放入 `/root/pineacam/`。`systemctl restart pineacam-tools` 后板端 GET `/health` 返回 200，仅说明服务响应。GET `/agv/status` 返回 200：`maix-uart`、`DRAFT`、`/dev/ttyS2`、115200 8N1、B0 TX/B1 RX、无流控，`uart_open=false`、`tx_frames=0`、`rx_bytes=0`、`peer_ack=null`。

板端 Python `http.client` 向 `127.0.0.1:8000` 仅请求一次 `POST /agv/command`，正文 `{"action":"stop"}`。完整响应状态及正文如下，与[原始日志](evidence/real-first-stop-tx.jsonl)一致：

```text
HTTP 200 OK
{"protocol": "PineCAM-AGV v1 DRAFT（项目草案）", "protocol_label": "DRAFT", "backend": "maix-uart", "wire_tx": null, "peer_received": null, "peer_ack": null, "vehicle_motion": null, "ts": 1798558974.260921, "action": "stop", "seq": 0, "type": 1, "frame_hex": "A55A0100010000000000000006006F425A", "sent_hex": "A55A0100010000000000000006006F425A", "transport_ok": true, "rx_hex": "", "error": null}
```

`/proc/tty/driver/serial` 的 UART2 行：

```text
23:42:54.243791  2: uart:16550A mmio:0x04882000 irq:7 tx:0 rx:0 CTS
23:42:54.841028  2: uart:16550A mmio:0x04882000 irq:7 tx:17 rx:0 RTS|CTS|DTR
```

`write()` 返回值等于帧长时服务才置 `transport_ok=true`，据此确认返回 17（响应没有单列返回值）。内核独立计数 TX +17、RX +0。`/proc/40099/fd/8` 指向 `/dev/ttyS2`。随后 GET `/agv/status` 为 200，`uart_open=true`、`tx_frames=1`、`rx_bytes=0`、`last_action=stop`、`last_tx_hex=A55A0100010000000000000006006F425A`、`last_rx_hex=""`、`peer_ack=null`。未采引脚波形，无 MC02 或车辆侧证据。

未发现运行中的 Harness。核对配置与备份一致后，在 `/root/pineacam` 执行 `python3 merge_o5_config.py --snippet /root/pineacam/o5_tools_snippet.json --replace-http-tools`，另存 `/root/o5_config.json.bak-20261229-234347`。实际 HTTP 列表与片段逐项一致：`agv_command`、`take_photo`、`get_board_status`。

部署 `main.py`、`app.yaml`、`icon.png` 到 `/maixapp/apps/toolbox_console/`，在应用父目录执行 `python3 gen_app_info.py`、`python3 /root/pineacam/bin/pin_app.py --app-id toolbox_console`，确认紧跟 `[basic]` 后 `systemctl restart launcher`。在应用目录执行 `python3 main.py --shot /root/pineacam/logs/agv-console.png`。[真机图](console.png) 640×480，SHA-256 `b6657e0bc58e4f450cb04242e26abfa88fb54491bab61270287ec98b512038a0`。目视确认标题、UART2 本机已打开、TX 1 帧、RX 0 B、NO PEER ACK、最近写入“停止”及完整 TX 与日志相符，六键无裁切或重叠。为避免触摸触发额外发送，未启动交互 GUI。

23:44:30 复核 `launcher` 和 `pineacam-tools` 均 active，未发现后台 o5，仍为 `maix-uart`、TX 1 帧、RX 0 B，内核计数未再增加。日志与取回文件 SHA-256 均为 `46996cef16ef645a3e766b913252d64716c7f838f38b3e7d7bf80b8276b55471`。
