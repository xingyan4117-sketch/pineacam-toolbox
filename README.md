# PineCAM Toolbox · AGV 串口控制台

**PineCAM-AGV v1 DRAFT（项目草案）** 只实现 PineCAM 发送端。帧的设计意图来自 AGV 设计规范 §5.1 的上位机自定义帧；以下字节、单位、动作和 CRC 均为项目约定。DM-MC02 手册没有定义这套 AGV 帧或 ACK，当前 MC02 固件只有 SBUS 旧电机控制路径，不能接收本草案。

**第 3 阶段：PineCAM 侧已在真机发送一次安全 `stop`，MC02 未接通，对端仍未验证。** 本机写入与内核 TX 计数不证明物理波形、对端接收、回执、电机反馈或车辆动作。见[分层验证记录](docs/VERIFICATION.md)。

```text
板载 AGV 串口控制台 ─┐
                     ├─ 127.0.0.1:8000 → tools_server.py → agv_protocol.py → MaixPy UART2
CPM Harness / o5 ────┘                  └─ /photo、/sysinfo、/health
```

## 设计接线（尚未实物测试）

Sipeed [MaixPy 串口教程](https://wiki.sipeed.com/maixpy/doc/zh/peripheral/uart.html) 的 MaixCAM2 表和复用示例列出 UART2 的 `B0 / B1 / /dev/ttyS2`，并说明 3.3 V TTL 电平和 115200 8N1。按 [UART API](https://wiki.sipeed.com/maixpy/api/maix/peripheral/uart.html) 的默认格式使用 8 数据位、无校验、1 停止位、无硬件流控。项目选用 **UART2，115200 baud，3.3 V TTL**。

| PineCAM | 方向 | DM-MC02 建议 USART1 |
|---|:---:|---|
| B0 / U2T / `UART2_TX` | → | PA10 RX |
| B1 / U2R / `UART2_RX` | ← | PA09 TX |
| GND | 共地 | GND |

两板分别供电，不接两板间的 5V/VCC，不接 SBUS，不接 RS485。表中是待核实的接线设计；PineCAM 引脚可复用不代表对端运行了接收程序。

## 下行帧 · 固定 17 字节

偏移从 0 起。所有多字节字段均为小端；速度用有符号二进制补码。`board/agv_protocol.py` 无板端依赖，`frame_for_action(action, seq).encode()` 返回 `(bytes, 大写连续十六进制字符串)`。越界、非整数或未知动作直接拒绝。

| 偏移 | 编码 | 草案约定 |
|---|---|---|
| 0–1 | 两字节 | `A5 5A` |
| 2 | uint8 | 版本 `01` |
| 3 | uint8 | seq，0…255，255 后回到 0 |
| 4 | uint8 | type，`01` 速度模式，`04` 急停 |
| 5–6 | int16 LE | linear.x，−3000…3000 mm/s |
| 7–8 | int16 LE | linear.y，−3000…3000 mm/s |
| 9–10 | int16 LE | angular.z，−3140…3140 mrad/s，按 ROS 约定逆时针为正 |
| 11 | uint8 | 升降目标，0…20 cm；六个动作均为 0 |
| 12 | uint8 | bit0 急停，bit1 使能，bit2 自动模式，bit3 升降允许；高四位为 0 |
| 13 | uint8 | 保留 `00` |
| 14–15 | uint16 LE | CRC 低字节在前，高字节在后 |
| 16 | uint8 | 帧尾 `5A` |

CRC-16/CCITT-FALSE 仅覆盖偏移 **2…13** 共 12 字节，`poly=0x1021`、`init=0xFFFF`、`xorout=0`、`refin=false`、`refout=false`。ASCII `123456789` → `0x29B1`。软件构帧示例：`forward`，seq=0，CRC=`0xF4AB`，线上顺序 `AB F4`：

```text
A5 5A 01 00 01 96 00 00 00 00 00 00 06 00 AB F4 5A
```

| action | type | x (mm/s) | y (mm/s) | z (mrad/s) | flags |
|---|---|---:|---:|---:|---|
| `forward` 前进 | `0x01` | 150 | 0 | 0 | `0x06` |
| `backward` 后退 | `0x01` | −150 | 0 | 0 | `0x06` |
| `left` 左转 | `0x01` | 0 | 0 | 500 | `0x06` |
| `right` 右转 | `0x01` | 0 | 0 | −500 | `0x06` |
| `stop` 停止 | `0x01` | 0 | 0 | 0 | `0x06` |
| `estop` 急停 | `0x04` | 0 | 0 | 0 | `0x03` |

普通运动和停止为使能＋自动；急停为急停＋使能。没有单独的升降命令。草案未定义上行状态格式或 ACK 解析。

## 本机 HTTP 与证据

`board/tools_server.py` 使用单线程 `HTTPServer`，固定监听 `127.0.0.1`。第一次合法命令才在主线程设置引脚复用、导入并打开 MaixPy UART；无自动相机或麦克风初始化。生产入口只使用 `maix-uart`，没有切换到测试后端的环境变量。

- `POST /agv/command` 只接受形如 `{"action":"forward"}` 的 JSON 对象。每次只尝试一帧；合法请求按进程内 seq 递增，失败也占号。坏请求 HTTP 400，不占号、不写串口。打开、短写、读取或日志失败返回 HTTP 503 和 `error`。
- `GET /agv/status` 不打开串口，不发送帧；已打开时非阻塞收取迟到字节。返回 `uart_open`、`device`、`baud`、`format`、`flow_control`、`tx_pin`、`rx_pin`、`tx_frames`、`rx_bytes`、`last_tx_hex`、`last_rx_hex`、`last_action`、`timestamp`、`error`。计数自本进程启动起算；最近动作和 TX 仅更新于完整写入，RX 保留最近非空原始片段。
- 两者都标识 `protocol`、`protocol_label: "DRAFT"`、`backend`。`frame_hex` 是软件构帧；命令结果 `transport_ok=true`、`sent_hex` 和 `tx_frames` 只表示本机 `write()` 报告完整 17 字节。若随后读取失败，仍保留写入结果并报错。写入后最多等 12 ms，单次最多读取 256 字节；`rx_hex` 无数据为 `""`。读到字节也无法确认来源或对应哪一帧。
- **物理 TX** `wire_tx`、**对端接收** `peer_received`、**回执** `peer_ack`、**车辆动作** `vehicle_motion` 均为 `null`。UART 打开、HTTP 200 和任何本机计数均不能证明对端在线、停车或运动。
- 每次合法尝试向 `/root/pineacam/logs/agv.log` 追加一行 JSON，包括 `ts`、`action`、`seq`、`type`、完整 `frame_hex`、`sent_hex`、`transport_ok`、`rx_hex`、`peer_ack`、`backend` 和 `error`。未完整写入时 `sent_hex` 为空。

## 控制台、o5 与配置

`app/toolbox_console/` 保留应用 ID `toolbox_console`。640×480 屏幕显示设备、波特率、本机开关状态、TX 帧数、RX 字节数、最近动作和原始十六进制片段。`NO PEER ACK` 表示没有可验证的回执。`--shot` 仅查询状态并用 MaixPy 渲染，见[真机截图](docs/console.png)。

方向键按住约每 150 ms 请求一帧，松手或滑出立即请求 `stop`。短按不排队补发方向。`estop` 覆盖待发的普通停止；采样中断 300 ms、持有方向时退出或 HTTP 失败也会尝试停止并取消续发。触摸和 HTTP 分线程，单次 HTTP 超时设为 200 ms，状态约每秒查询。已发出的请求无法撤回，超时也无法保证停止帧送达。此界面没有实车制动保证。

`board/o5_tools_snippet.json` 声明前台 `agv_command`（只发一帧，不自动续发）、`take_photo`（`POST /photo`，按需打开相机）和后台 `get_board_status`（`POST /sysinfo`）。`GET /health` 只检查进程。部署时，`tools_server.py` 与 `agv_protocol.py` 必须同目录；`board/install_tools.sh` 管理服务。退出 Harness 后再用 `board/merge_o5_config.py` 合并工具声明，先备份并核对已有配置：默认保留其他名称的声明。显式传入 `--replace-http-tools` 时仅保留片段的 HTTP 列表，按首次出现顺序去重，同名以最后一项为准。先用 `--dry-run` 核对；明确的空列表会清空 HTTP 工具。

| 环境变量 | 默认值 | 用途 |
|---|---|---|
| `PORT` | `8000` | 服务和界面端口；修改时同步调整工具 URL |
| `AGV_UART_DEVICE` / `AGV_UART_BAUD` | `/dev/ttyS2` / `115200` | 设备路径、整数波特率 |
| `AGV_UART_TX_PIN` / `AGV_UART_RX_PIN` | `B0` / `B1` | 复用功能固定为 `UART2_TX` / `UART2_RX` |
| `AGV_LOG_PATH` | `/root/pineacam/logs/agv.log` | JSONL 文件路径 |
| `TOOLS_TOKEN` | 空 | 启用时所有 POST 和 GET 状态要求 `X-Auth`；界面读取同一变量，o5 调用方需另配请求头 |
| `ALLOW_EXEC` | `0` | `/exec` 默认关闭，只有显式 `1` 才执行 |

## 第 3 阶段真机证据

2026-12-29 23:42:54（UTC+8），板端 `POST /agv/command` 请求 `{"action":"stop"}` 一次，HTTP 200，`maix-uart`、`seq=0`、`transport_ok=true`、`rx_hex=""`、`peer_ack=null`。UART2 内核 TX 0 → 17、RX 0 → 0。`/root/pineacam/logs/agv.log` 的[唯一原始行](docs/evidence/real-first-stop-tx.jsonl)记录了完整帧。板端 `--shot` 渲染如下（640×480）；未验证触摸或 o5 Function Call。

![AGV 串口控制台，TX 1 帧，RX 0 B，无对端回执](docs/console.png)

## 离线复核

在仓库根目录使用 Python 3.11+ 标准库运行 `python -m unittest`。测试用真实本机 HTTP 服务和显式注入的 `test-recording` 记录器检查软件行为，不打开硬件或模拟 ACK。测试数据不能作为真机 TX 证据。

MIT License。社区项目，非设备或模型厂商官方协议。
