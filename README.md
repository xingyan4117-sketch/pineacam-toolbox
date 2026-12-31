# PineCAM Toolbox · AGV 串口控制台

**第 12 阶段 · 2026-12-30 · PineCAM 0.3.0 / MC02 BENCH v4。** 按操作者指令解除 PineCAM 台架发送限制。未接电机和动力。桌面打开 **AGV 串口控制台**（`toolbox_console`），可用前进、后退、左转、右转、停止、急停六键。MC02 仍只接受 STOP；其余合法动作返回 `03` 拒绝。固件不初始化电机或 CAN。

MC02 LCD 同屏显示最近一条通过 CRC 的完整帧、判定结果、动作、序号、type、flags、CRC 和三行原始十六进制（6 / 6 / 5 字节），同时显示收帧、ACK、接受、拒绝、错误和 PE2 边沿。首次接收前为 `WAIT RX`。

本次 UART4 ↔ USART10 实测仅三帧，全部 HTTP 200。每帧内核 TX +17 B、RX +12 B，LCD 已写文本、MCU `agv_last_frame` 与请求的 17 B 完全一致。实拍仍待补充。

| 请求与真实日志 | seq | ACK 状态 / 有效帧数 | LCD 写入结果（DAP） |
|---|---:|---|---|
| [STOP](docs/evidence/v6/stop.jsonl) | 0 | 00 接受 / 1 | [RX OK STOP S0](docs/evidence/v6/stop-decoded.json) |
| [FORWARD](docs/evidence/v6/forward.jsonl) | 1 | 03 拒绝 / 2 | [RX REJECT FWD S1](docs/evidence/v6/forward-decoded.json) |
| [最终 STOP](docs/evidence/v6/final-stop.jsonl) | 2 | 00 接受 / 3 | [RX OK STOP S2](docs/evidence/v6/final-stop-decoded.json) |

[实测过程及完整帧](docs/VERIFICATION.md) · [固件、符号和哈希](firmware/mc02_bench/README.md) · [原始证据](docs/evidence/v6/)。未验证车辆动作、电机反馈、实物错帧、手指触摸或 o5 Function Call。

![PineCAM 板端渲染，六键，UART4 ACK OK seq=2 count=3](docs/console.png)

## 接线和端口

默认 UART4 `/dev/ttyS4`，115200 8N1、无流控，3.3 V TTL。台架接线 A21 `UART4_TX` → USART10 PE2 RX AF4；A22 `UART4_RX` ← PE3 TX AF11；共地，供电不互连。服务不切换硬件复用。

`AGV_UART_PORT=4` 为默认值；历史复现可选 `2`（/dev/ttyS2、B0/B1、UART2_TX/RX）。AGV_UART_ 前缀的 DEVICE、BAUD、TX_PIN、RX_PIN、TX_FUNCTION、RX_FUNCTION 如设置必须与端口配套，否则启动失败。

部署前确认 Python fcntl/termios/select 和 pinmux；用 `fuser -v /dev/ttyS4`、`lsof /dev/ttyS4` 或 `ls -l /proc/[0-9]*/fd/* | grep /dev/ttyS4` 检查。首次打开前应无持有者，打开后仅工具服务一个 fd。服务先扫描 /proc，再用非阻塞 flock 和 TIOCEXCL；不能排除竞态、别名、隐藏或特权进程。AGV 路径不导入 maix；launcher、MaixPy UI 和 /photo 可能启动默认通信监听器。先单独验证后端，避免同时使用相机；启动 UI 后重新核查。冲突时停止验收，待授权后暂停 launcher 或采用厂商支持的配置。未确认唯一读写者前不得发帧。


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

## PineCAM-AGV ACK v1 DRAFT

固定 12 字节：`5A A5 | 01 | echo_seq | status | rx_ok_count_u32le | crc16_le | A5`。CRC 同下行算法，覆盖偏移 2…8。00 只接受完全匹配 stop 的帧；03 对其他合法动作（含 estop）明确拒绝；两者都递增 valid 计数。01 版本错误、02 字段非法只作诊断，不增 valid。坏 CRC、坏尾、截断不回执。

本机完整写入后分段等待最多约 80 ms，每次最多 20 ms，累计最多 64 字节；收足即校验，超长整段拒绝。只接受严格 12 字节、头尾/版本/CRC/本次序号/动作状态匹配、计数大于上次（初值 0）的 00 或 03。计数回退或回卷不自动重建基线。`peer_received=true` 仅代表通过校验；`peer_ack.acceptance` 只有 00 为 true。其他情况两字段为 null，`ack_error` 记录原因，`rx_raw` 保留本次原始十六进制，迟到片段只更新 `last_rx_hex`。`wire_tx`、`vehicle_motion` 恒为 null。

单线程服务仅监听 127.0.0.1，首次合法命令按需打开 `posix-termios`。状态与 JSONL 包含 uart_id、设备、引脚、功能、格式、波特率、后端和回执字段。

- `POST /agv/command` 只接受形如 `{"action":"forward"}` 的 JSON 对象。六个动作均可直接发送，不依赖许可文件。每次只尝试一帧；合法请求按进程内 seq 递增，失败也占号。坏请求 HTTP 400，不占号、不写串口。打开、短写、读取或日志失败返回 HTTP 503 和 `error`。
- `GET /agv/status` 不打开串口，不发送帧；已打开时非阻塞收取迟到字节。返回 `uart_open`、`device`、`baud`、`format`、`flow_control`、`tx_pin`、`rx_pin`、`tx_frames`、`rx_bytes`、`last_tx_hex`、`last_rx_hex`、`last_action`、`timestamp`、`error`。计数自本进程启动起算；最近动作和 TX 仅更新于完整写入，RX 保留最近非空原始片段。
- 两者都标识 `protocol`、`protocol_label: "DRAFT"`、`backend`。`frame_hex` 是软件构帧；命令结果 `transport_ok=true`、`sent_hex` 和 `tx_frames` 只表示本机 `write()` 报告完整 17 字节。若随后读取失败，仍保留写入结果并报错。
- 每次合法尝试向 `/root/pineacam/logs/agv.log` 追加一行 JSON，包括 `ts`、`action`、`seq`、`type`、完整 `frame_hex`、`sent_hex`、`transport_ok`、`rx_hex`、`peer_ack`、`backend` 和 `error`。未完整写入时 `sent_hex` 为空。

## 控制台、o5 与配置

`app/toolbox_console/` 保留应用 ID `toolbox_console`。640×480 屏幕显示设备、波特率、本机开关状态、TX 帧数、RX 字节数、最近动作和原始十六进制片段。`NO PEER ACK` 表示没有可验证的回执。`--shot` 仅查询状态并用 MaixPy 渲染，历史 UART2 见[真机截图](docs/evidence/v5/uart2.png)。

按住方向键立即发送，并约每 150 ms 续发；松手、滑离、触摸采样中断超过 300 ms 或按住时退出会请求 STOP。急停抢占待发停止，不能打断已经在途的请求。方向请求异常最多补一次 STOP，停止失败或空闲轮询失败不会反复发 STOP。`ACK REJECTED` 是对端明确拒绝，HTTP 200 不表示动作获准。**BENCH 不执行任何车辆动作，包括急停**。

`board/o5_tools_snippet.json` 声明前台 `agv_command`（只发一帧，不自动续发）、`take_photo`（`POST /photo`，按需打开相机）和后台 `get_board_status`（`POST /sysinfo`）。`GET /health` 只检查进程。部署时，`tools_server.py` 与 `agv_protocol.py` 必须同目录；`board/install_tools.sh` 管理服务。退出 Harness 后再用 `board/merge_o5_config.py` 合并工具声明，先备份并核对已有配置：默认保留其他名称的声明。显式传入 `--replace-http-tools` 时仅保留片段的 HTTP 列表，按首次出现顺序去重，同名以最后一项为准。先用 `--dry-run` 核对；明确的空列表会清空 HTTP 工具。

| 环境变量 | 默认值 | 用途 |
|---|---|---|
| `PORT` | `8000` | 服务和界面端口；修改时同步调整工具 URL |
| `AGV_LOG_PATH` | `/root/pineacam/logs/agv.log` | JSONL 文件路径 |
| `TOOLS_TOKEN` | 空 | 启用时所有 POST 和 GET 状态要求 `X-Auth`；界面读取同一变量，o5 调用方需另配请求头 |
| `ALLOW_EXEC` | `0` | `/exec` 默认关闭，只有显式 `1` 才执行 |

## 台架接线与串口交接

桌面空闲时 launcher 持有 ttyS4，切入控制台后界面用 `comm.rm_default_comm_listener()` 释放默认监听，仅经本机 HTTP 通信。服务独占打开后按 115200 8N1 配置，只清理开口前的 RX；每次写入和状态读取前复查有无其他持有者。退出时先处理待发制动，工作线程正常结束后 `POST /agv/release`（`{}`）关闭服务串口，保留最后回执与计数，不发帧。桌面与工具服务不能同时抢读。`--shot` 导入 MaixPy 也可能短暂拉起监听，应避开收发窗口。

- [只读复用检查](board/read_uart4_mux.py)：仅限 MaixCAM2。debugfs 的 TMS/TCK 对应 A21/A22，不能单凭 `UNCLAIMED` 判断功能。实测停服前后及 POSIX 已打开时，两项 mux 都是 UART4。
- [只读启动采集](board/capture_uart4.py)：需与两个板端脚本同目录，串口无占用。先等 `READY` 再复位 BENCH，窗口 12 秒；串口只读，记录时间、hex、ASCII 和内核计数。每次复位后前 3 秒为诊断期，等采集退出再启动独占服务。
- 请按信号名核对 PineCAM 的 6P 口与 MC02 的 UART10，勿把 UART2 排针、邻近的 CAN3 或电源脚当信号脚。未独立采集物理波形，未验证实物负例、触摸延迟、o5 Function Call 或实车动作。

## 离线复核

在仓库根目录使用 Python 3.11+ 标准库运行 `python -m unittest`。测试用真实本机 HTTP 服务和显式注入的 `test-recording` 记录器检查软件行为，不打开硬件；ACK 向量仅限测试，GCC 可用时编译运行 C 解析器和完整 LCD 排版自检。测试数据不能作为真机 TX 证据。

## 历史记录（各阶段状态仅指当时）

**第 11 阶段 · 2026-12-30：再次换线后，PineCAM ↔ MC02 双向帧及 ACK 在无电机、无动力台架通过。** 启动心跳 5 条共 80 B；仅发一次获准 STOP，MC02 收到完整 17 B、接受 1 帧，PineCAM 收到匹配的 12 B ACK。当时的服务已恢复，默认拒发。未验证电机反馈、车辆动作、实物负例、o5 Function Call 或 LCD 成功状态实拍。

[第 11 阶段验证](docs/VERIFICATION.md) · [真实日志](docs/evidence/v5/stop.jsonl) · [DAP 解码](docs/evidence/v5/post1-decoded.txt)

![UART4 台架 STOP，ACK OK seq=0 count=1](docs/evidence/v6/stage11-console.png)

**第 10 阶段 · 2026-12-30 换线后：MC02 → PineCAM 启动心跳通过，反向 stop 未到达，端到端仍阻塞。** [实收 5 条、80 B](docs/evidence/v4/heartbeat.txt)。两次单次许可 stop（seq 0、1）均无 ACK，ttyS4 TX +34、RX +0，PE2 双沿及 MCU RX 均为 0。已恢复服务和默认锁定。[第 10 阶段记录](docs/VERIFICATION.md) · [全部记录](docs/evidence/v4/)。无电机、无动力，车辆动作未验证。

换线前历史证据：[PineCAM 403 锁定，TX/RX 0](docs/evidence/photos/pinecam-console-locked-403.jpg) · [MC02 73 s WAIT RX](docs/evidence/photos/mc02-lcd-v3-wait-rx-73s.jpg)。以下阶段均为历史记录。

**第 9 阶段 · 2026-12-30：未通过，真机发送已锁定。** 计划内两次 stop 后出现额外 100 帧，本阶段实际写入 30 stop、39 方向、33 estop，违反台架限制，全部无 ACK。[完整事件及诊断](docs/VERIFICATION.md) · [原始日志](docs/evidence/v3/stage9/session.jsonl)。操作者提供实拍：[MC02 LCD 可读，WAIT RX](docs/evidence/photos/mc02-lcd-v3-wait-rx.jpg) · [PineCAM 503 占用，未发送](docs/evidence/photos/pinecam-console-uart-busy.jpg)。

**第 9 阶段桌面入口（历史）**：在 launcher 打开 `toolbox_console`。控制台导入 MaixPy 后移除自身默认通信监听；桌面空闲时 launcher 持串口属正常。打开控制台后状态轮询不打开串口，首次获准写入才打开。若仍报 503，核查持有者，不要并用相机或另开 MaixPy。已验证 [锁定前的板端渲染](docs/evidence/v3/stage9/no-ack.png)，只是本机已打开。最终保护版方向和急停均禁用，不能用于车辆。现阶段只看状态，勿发命令。

**第 8 阶段 · 2026-12-30：v3 已烧录，整片回读一致。端到端未通过。** 新增 1/4 次 stop，ttyS4 TX +17、RX +0，PE2 无边沿，MCU 未收帧。反向 PE3 心跳升降沿各 256 次，PineCAM 收到 0 B。两服务已恢复。下一步同步测接口两端波形。[实测与阻塞](docs/VERIFICATION.md) · [原始记录](docs/evidence/v3/stage8/)

**第 7 阶段 · 2026-12-30：门禁未通过，台架中断。** 已实读两端启动基线；MCU 时钟、BRR 和 PE2/PE3 方向与设计相符。Horco 被移除且 .35 SSH 超时，新增 stop **0 次**。BENCH v3 已离线重建，加入 PE2/3 双沿、IDR 采样和 LCD 实时诊断，未烧录。待恢复原台架后实测；目前不能断定硬件故障或要求换线。[证据与未测项](docs/VERIFICATION.md) · [构建与哈希](docs/evidence/v3/build.txt) · [资料核对](docs/evidence/v3/sources.txt)。

**第 6 阶段 · 2026-12-30：MC02 BENCH v2 已烧录并回读通过；UART4 双向通信仍未通过。** 板端驱动已用官方 LCD 初始化和字库写出 `AGV BENCH V2 / WAIT RX`；[DAP 快照](docs/evidence/v2/ram-late.txt)显示刷新持续、RX 和 ACK 为 0。板载 LCD 实拍待操作者上传，尚不能确认实际发光、方向或可读性。未接电机、动力，未验证车辆动作。

本阶段仅发 [1 次真实 stop](docs/evidence/v2/real-stop.jsonl)，ttyS4 TX +17、RX +0；MC02 PE2 未观测到下降沿。反向 5 条 ASCII 启动标识在 PE3 计到 256 个下降沿，PineCAM [只读窗口](docs/evidence/v2/heartbeat.txt)收 0 B。启动标识不能作为 ACK。见[分层验证、接口图差异与下一步](docs/VERIFICATION.md)和[固件、构建与符号](firmware/mc02_bench/README.md)。[第 5 阶段失败记录](docs/evidence/real-uart4-stop-no-ack.jsonl)保留；UART2 仅为历史。两种帧均为项目草案。

### 第 3 阶段 UART2 历史证据（已过期，不代表当前链路）

2026-12-29 23:42:54（UTC+8），板端 `POST /agv/command` 请求 `{"action":"stop"}` 一次，HTTP 200，`maix-uart`、`seq=0`、`transport_ok=true`、`rx_hex=""`、`peer_ack=null`。UART2 内核 TX 0 → 17、RX 0 → 0。`/root/pineacam/logs/agv.log` 的[唯一原始行](docs/evidence/real-first-stop-tx.jsonl)记录了完整帧。板端 `--shot` 渲染如下（640×480）；未验证触摸或 o5 Function Call。

![AGV 串口控制台，TX 1 帧，RX 0 B，无对端回执](docs/evidence/v5/uart2.png)

MIT License。社区项目，非设备或模型厂商官方协议。
