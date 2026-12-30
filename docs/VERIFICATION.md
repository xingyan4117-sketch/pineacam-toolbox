# 第 6 阶段 · 2026-12-30 · BENCH v2 与 UART4 复测

**固件通过写入和整片比对，UART4 两个方向都没有接收证据。** 本阶段 1 次 stop，0 次重试。不能把内核 TX、本机写入、MCU 启动标识或屏幕状态当作对端 ACK。未接电机、动力，未操作线束、跳线、电压、保护位或选项字节，没有 CAN 发送或车辆动作验证。以下时间为 UTC+8，OpenOCD 日志以 UTC 标记。

## 两端实测

| 时间 / 阶段 | 真实观察 | 证据 |
|---|---|---|
| 14:58 停服前后 | ttyS4 TX 17、RX 0。停工具服务再停 launcher 后无持有者。TMS/TCK 复用值未变 | [服务、FD、复用、部署](evidence/v2/pinecam.txt) |
| 15:01:15–27 | PineCAM 唯一只读 FD，115200 8N1，先就绪再写入并复位 MCU；12 秒内 raw 为空，内核 RX +0 | [带时间的原始窗口](evidence/v2/heartbeat.txt) |
| 复位后 17 s | MCU 心跳 TC=5，PE3 下降沿 256，PE2 为 0。LCD ready=1、fault=0、更新 18 次 | [启动 RAM](evidence/v2/ram-boot.txt) |
| 15:02:52 | POST `{"action":"stop"}`，HTTP 200、seq=0、transport_ok=true，TX 17→34、RX 0→0。单一 FD，端口 active，tx_frames=1，rx_bytes=0，rx_raw 为空，no ACK，peer_received/peer_ack 均 null；1.2 s 后仍无迟到字节 | [HTTP 与内核](evidence/v2/stop-session.txt) · [原始 JSONL](evidence/v2/real-stop.jsonl) |
| stop 前 / 后 / 稍后 | PE2 下降沿 0→0→0、PE3 256→256→256，rx_bytes、valid、accepted、rejected、CRC、format、overrun、UART 错误位、tx_timeout、ack_tx 都为 0；last_frame 全零，seq/status 零值尚无帧语义 | [前](evidence/v2/ram-before-stop.txt) · [后](evidence/v2/ram-after-stop.txt) · [延迟](evidence/v2/ram-late.txt) |
| 15:03:14–32 | 恢复 launcher 后再启动 pineacam-tools，取消临时恢复定时器。启动时 curl 首次连接被拒，重试和独立复查均正常。两服务 active，launcher 10048/fd/4 重新持有 ttyS4，常驻进程未打开端口，TX 34、RX 0 | [恢复与复查](evidence/v2/pinecam.txt) |

[固件与构建方法](../firmware/mc02_bench/README.md) · [链接、map、向量和哈希](evidence/v2/build.txt) · [OpenOCD 命令、原始输出及比对](evidence/v2/flash.txt)。Horco 507211265640，SWD 1 MHz，DPIDR 0x6ba02477，DBGMCU 0x10016483，1024 KiB。首轮双读在 110 s 主机超时，第二个文件 724992 B 作废。单独重读后，私存 `../_repos/agv-mc02-v2-20261230/{before1,before-repeat}.bin` 各 1048576 B，两者与第 5 阶段 after.bin 逐字节一致，SHA-256 `b623c915385a58575ba08f45948b64cc1e27c757eba52b221e9aede08a31c46f`。只烧录本次 BENCH.hex（`b6b84237b1e49d33acfb59c76ce9c7e04f2fddab0b318c051c02fe4829430432`），写入并 verify 12896 B，reset run 后独立整片回读 `457c128551a22f73877973882642e9378f8a5086212cc453b0d33ef4d812b297`。0x08000000–0x0800325f 零差异，首扇区余下为 FF，0x08020000 起与备份相同。

## 如何解释这些读数

- **LCD**：快照使用当前 map，未停核、未读 USART RDR。10 行 `agv_lcd_text` 是固件发送完成的内容；标题 AGV BENCH V2，状态 WAIT RX，RX/VALID/ACCEPT/REJECT/ERRORS/ACK TX 全零，未分类前 SEQ 和 STATUS 显示横线。开机秒数 17→79→97→115，更新 18→80→98→116，累计 SPI 字节 370066→1219714→1466386→1713058，单条扫描线最大观测 2 ms。PB10/11 高、SPI1 CFG1=0x20000007、CFG2=0x86420000。驱动有持续写入证据；未读面板 GRAM，板载 LCD 实拍待操作者上传。没有 UART4 成功截图，原 console.png 仅为 UART2 历史。
- **PineCAM**：实际连到 root@192.168.137.35（.39 只作既有主机密钥别名）。[MaixCDK 的 MaixCAM2 pinmap](https://github.com/sipeed/MaixCDK/blob/main/components/peripheral/port/maixcam2/maix_pinmap.cpp) 与 [MaixPy UART](https://wiki.sipeed.com/maixpy/doc/zh/peripheral/uart.html) 对应 A21 TX / A22 RX。debugfs 2300000.pinctrl 的 pin 92 TMS / 93 TCK 可选 UART4_TXD / RXD；UNCLAIMED 是内核所有权状态。[只读脚本](../board/read_uart4_mux.py) 以 O_RDONLY、PROT_READ 读取 0x02302090=0x00010003、0x0230209c=0x00010083，位 18:16 均为 1。两服务停用、打开 POSIX 端口及恢复后均相同。ttyS4 为 serial4 / ax_uart@6081000。POSIX 不主动设复用；当前无需导入 Maix 或修改引脚。
- **隔离**：备份 `/root/mc02-v2-20261230.Knd2bx`。更换 tools_server.py（首次打开配置完成后 TCIFLUSH，发送后不清空，ACK 规则不变），核对 SHA-256。停服时已有 89 行日志，其中 49 行 POSIX 写入未成功，期间有其他调用，未计入本次。两服务均停止后用部署文件的 `make_server(port=0)` 在 127.0.0.1:43821 启动临时鉴权实例，实际 POSIX 设备，未注入测试传输。检查独占、状态和文件偏移，创建独占尝试标记后只 POST 一次。新增行偏移 52045、长度 673、SHA-256 `4bc7cb221588845a97e3433f7f5287cd9a85e1c6a908f9cbddf6bf971d727b93`，板端复算相符。
- **物理层定位**：GPIOE AFRL=0xb400、IDR=0x800c（采样瞬间 PE2/3 高；PE2 有上拉，不证明连通）。USART10 CR1/2/3=0x2d/0/1、BRR=0x22c，NVIC ISER4=0x10000000。EXTICR1=0x4400、FTSR1 低位 0xc、IMR1 低位 0xc、ISER0=0x300。独立按各字节起始 0、LSB 先发 8 位、停止 1 统计 1→0：5 条启动串共 80 B 应为 256 次，MCU PE3 观测吻合；不证明 A22 有波形或实测波特率。[只读接收脚本](../board/capture_uart4.py) 未收到它们。反向本次 `A55A0100010000000000000006006F425A` 理想应有 33 次下降沿，PE2 连一次也没观测到。EXTI 不是逻辑分析仪；计数不能单独定性哪根线或哪块硬件损坏。问题早于 ACK 解析，缺少再次发送的依据。

## 离线复核

`python -m unittest discover -s tests -v`：31 项通过，含 GCC 原生解析器与严格 ACK 测试。另用本机 GCC 编译本次 display.c、protocol.c 和实际提取的字库，替代硬件寄存器，仅检查文字边界、等待、坏 CRC、接受、拒绝、最大计数、时钟回绕和 SPI 故障锁存；通过，未作为真机接收或照片证据。按 build.txt 的地址和长度把四份 snapshot 的每个 32 位词按小端展开，对照每次 23 个 agv_ 符号，全部相符。build.txt 末附统一 LF 后的源码哈希，便于与 Git 对照。

## 现场最有用的下一步

请操作者核对 [MaixCAM2 引脚图](https://wiki.sipeed.com/hardware/assets/maixcam/maixcam2_pins.jpg) 的 **6P 1.25 mm** 口与 MC02 **CAN3 旁 UART10**，按实际板版次、插头朝向和信号名确认 A21/TX → PE2/RX、PE3/TX → A22/RX、共地，不连两端电源。MC02 主板原理图 240124 第 2 页 P15 与管脚标注图 240127 第 2 页为四针，标 VCC、GND、RX PE02、TX PE03；随包主文档印刷第 7 页却列三针 GND、TX、RX。勿按不同资料的针号盲接。可先看 LCD 秒数是否变化，留一张能看清屏幕与插座的实拍；如有仪器，优先对照 PE3 和 A22 上的启动串，再由操作者安排在受控复测时同步测 A21 与 PE2。没有对端测量前，无法区分线束、共地、接口选错、引脚电气或其它板级问题。

---

# 第 5 阶段 · 2026-12-30 UART4 单次 stop：未收到 ACK

**烧录和部署通过，端到端未通过。** 操作者确认 UART4 A21 TX → MC02 UART10 PE2 RX，A22 RX ← PE3 TX，未接电机。115200 8N1、无流控。下文第 4B 与第 3 阶段为历史，旧 UART2 结果已过期。

## SWD 与 Flash

[OpenOCD 0.12.0 命令、输出与退出码](evidence/mc02-flash.txt)：Horco v0.2 CMSIS-DAP v2 WinUSB FAED:4870，序列号 507211265640，SWD 1000 kHz，DPIDR 0x6ba02477，Cortex-M7 r1p2。DBGMCU 0x5c001000 = 0x10016483（DEV_ID 0x483），0x1ff1e880 = 0x400 KiB，STM32H72x/73x 单区；与工程 H723VG 相符，不能凭系列 ID 判定封装。

在 halt 下从 0x08000000 两次读取 1048576 字节，恢复运行。私有 `../_repos/agv-mc02-backup-20261230/original{1,2}.bin` 逐字节一致，SHA-256 `760f87789d6462547ef2d4c8c9089ddc529825aea5b514df911f254ed9f03370`。解析旧 DM_AGV.hex（SHA-256 `c9025905f89d88028f323434f9ed16baf3f54ec8a730ac6fd9a1c90a4ec1f22e`）按地址比较，61448 字节中 59213 不同，不能用作原机备份。

[构建副本](../firmware/mc02_bench/README.md)两份 C 源及 AXF/HEX/MAP 哈希核对通过。仅写该 BENCH.hex，OpenOCD 额外擦除首扇区尾部 0x080010c0–0x0801ffff，验证 4288 字节，reset run。独立整片回读 SHA-256 `b623c915385a58575ba08f45948b64cc1e27c757eba52b221e9aede08a31c46f`，HEX 指定字节全相符，偏移 0x20000 起与原片相同。未改保护或选项字节。

## PineCAM 与独立观测（板端 UTC+8）

热点 192.168.137.35，按旧 .39 已知主机密钥校验，版本 maixcam2-2026-11-20-maixpy-v4.12.6。旧服务脚本、协议、logs、应用目录及 app.info 私存 `/root/pineacam-backup-20261230-144439/`。launcher 持有 ttyS4（2886/fd/3，后为 5317/fd/4）。设置临时恢复定时器，停止 launcher，确认无持有者；部署两脚本及 app.yaml、main.py、icon.png，五项 SHA-256 一致，重建索引并置顶。重启 pineacam-tools，未修改 unit。健康检查仅表示进程可用。

[HTTP 完整响应、内核和 FD](evidence/uart4-session.txt)：GET 状态为 posix-termios、UART4 /dev/ttyS4、A21/A22 UART4_TX/RX，未打开、TX/RX 0。14:45:51 板端本地仅一次 POST `/agv/command`，正文 `{"action":"stop"}`。HTTP 200，seq=0，transport_ok=true，`A55A0100010000000000000006006F425A` 与本地编码一致。内核 0x06081000 TX 0→17、RX 0→0，仅 5857/fd/5。`rx_raw` 为空，`ack_error="no ACK"`，peer_received、peer_ack、vehicle_motion 均为 null。[新增日志原行](evidence/real-uart4-stop-no-ack.jsonl)与板端 tail 哈希一致。约 30 秒后仍无迟到字节。

[运行中 SWD 读取](evidence/mc02-ram-after-stop.txt)：发送前、发送后及稍后 12 项均为零，包括 rx_bytes、valid、accepted、rejected、CRC、format、overrun、ack_tx、tx_timeout、last_seq/status 和 17 字节 last_frame。ticks 0x37c0c→0x37cbb，GPIOE MODER/AFRL 0xffffffaf/0xb400，USART10 CR1/CR2/CR3/BRR 0x2d/0/1/0x22c，ISR 0x6000d0。未观察到 MC02 接收字节，不能归因于 ACK 解析。debugfs pinmux-pins 未直接列出 A21/A22 或 UART4；应先核实板端实际复用及端点波形，不能凭内核计数认定物理输出。

重启工具服务释放 FD（进程计数随之清零），恢复 launcher，取消临时定时器。14:46:24 两服务 active，toolbox_console 紧随 basic，launcher 6185/fd/4 再占 ttyS4，生产并行使用仍有冲突。未重发，未生成新截图；docs/console.png 仍为历史 UART2。未独立测量 TX 波形、实物错误注入、触摸延迟或 o5 Function Call；未连接电机或动力，未验证车辆动作。

# 第4B阶段 2026-12-30 离线验证

python -m unittest：31 项通过，无跳过。含模拟 termios、ACK 向量、分片、拒绝、UI、GCC 实编 protocol.c 与 Python 互验。见[构建证据](../firmware/mc02_bench/README.md)。操作者称 UART4 ↔ USART10 已接线、无电机。SSH 192.168.137.39:22 重试超时；热点 .72 静态项身份未知。Windows 枚举 Horco CMSIS-DAP v2 FAED:4870，USB 序列号 507211265640、COM18。pyocd list 缺 yaml，未连接 SWD，DPID 和芯片 ID 未确认。

网络恢复后按 README 核对 pinmux 和独占。待授权确认目标、备份、烧录校验 BENCH、部署服务、单次 stop，对照原始帧、ACK 与 RAM 增量后更新记录。本阶段无烧录、复位、实发、实收或车辆动作证据。以下全文仅为历史。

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
