# 第 12 阶段 · 2026-12-30 · UTC+8 · BENCH v4 与 PineCAM 六键

**通过：无电机台架 UART4 ↔ USART10，STOP 接受、FORWARD 拒绝、最终 STOP 接受。** 基线 `fcb57d7`。操作者确认未连接电机和动力，授权取消 PineCAM 发送限制。六个动作共用本机 POSIX 后端，不读许可目录；MC02 的 `protocol.c` 未改，只有 STOP 返回 00。未启用电机、CAN 或运动输出。新证据在 [v6](evidence/v6/)，v5 及更早目录未修改。

## 固件和串口基线

- [原机双备份和 v3 产物](evidence/v6/preflight.txt)实读无误。协议和厂商 `dm_lcd.inc` 在本地含 CRLF，统一 LF 后与 v3 记录一致。[Keil 6.24 重建](evidence/v6/build.txt) 0 错误、0 警告；[v4 符号和哈希](../firmware/mc02_bench/README.md)。仅在隔离副本构建 BENCH，未链接旧主循环或 CAN 驱动。
- Horco `507211265640`，SWD DPIDR `0x6ba02477`，ID `0x10016483`、1024 KiB。[烧录前整片](evidence/v6/before.txt)与 v3 的 SHA-256 相同。[写入校验](evidence/v6/flash.txt) 13,824 B，reset run；[再次连接独立回读](evidence/v6/readback.txt)，[整片比对](evidence/v6/compare.txt)零差异：HEX 载荷、首扇区剩余 FF、其余旧字节。未改选项或保护。
- [入场](evidence/v6/entry.txt) `maixcam2-943c`，192.168.137.35，桌面独占 ttyS4。暂停两服务后首次[采集检查](evidence/v6/paused.txt)未及时看到 READY，未触发烧录；[该窗口收 0 B 且已释放](evidence/v6/capture-precheck.txt)。第二次确认 O_RDONLY 独占 READY 后才刷写。PineCAM [实收 5 条 v4 启动串](evidence/v6/heartbeat.txt)共 80 B，TX 保持 51，RX 237→317。与协议 ACK 分开计数。
- 按本次 map 读取 `0x24000068` 起 139 个小端 32 位字，另读 ticks、RCC、GPIOE 和 BRR，未读 RDR。每个 `*-decoded.json` 的原始 DAP 数据见同名去掉 `-decoded` 的 `.txt`。[WAIT](evidence/v6/wait-decoded.json) → [发帧前](evidence/v6/pre-stop-decoded.json) LCD 更新 59→185，ready=1、fault=0，RX、ACK=0。`agv_lcd_pending` 是待画页，`agv_lcd_text` 是已写到 SPI 的行，不能代替实物照片。

## 部署与发送边界

[部署](evidence/v6/deploy.txt)核对工具服务、协议、控制台 0.3.0、app.yaml 与工具片段的 SHA-256。保留原应用 ID、顺序和 `exec=main.py`。更新现有 o5 配置时只改 `agv_command.description`，配置及备份留在板上。[原 launcher 启动检查](evidence/v6/launcher-check.txt)期间工具服务暂停，控制台 PID 13396 打开屏幕和输入设备，未持有 ttyS4。随后暂停 launcher，先在截图进程导入 MaixPy 并移除默认监听，再启动[新服务 PID 13549](evidence/v6/service.txt)。服务开口前无持有者，开口后只有 13549/fd/5。未创建 permit。

板内单次脚本调用已部署的 `Controls.touch`，按键中心分别为 (220,260)、(220,180)、(220,260)，各只取一次 `_next`，将动作 POST 至 `127.0.0.1:8000/agv/command`。每次检查 PID、独占、计数、日志行数和上一步 DAP；本地及板端均记录单次尝试。未启动连发线程、重试或执行物理手指点击。HTTP 200 表示请求处理成功，`acceptance` 区分对端接受与拒绝。三条 `peer_received=true`，`ack_error`、`wire_tx`、`vehicle_motion` 均为 null。

| 时间 / HTTP 与内核 | seq / 动作 | `sent_hex` = `last_frame` = LCD 三行去空格 | 真实 `rx_raw` / ACK | status / acceptance / count |
|---|---|---|---|---|
| [23:27:17](evidence/v6/stop-http.txt) | 0 / [STOP](evidence/v6/stop.jsonl) | `A55A0100010000000000000006006F425A` | `5AA5010000010000001B3FA5` | 00 / true / 1 |
| [23:27:29](evidence/v6/forward-http.txt) | 1 / [FORWARD](evidence/v6/forward.jsonl) | `A55A010101960000000000000600E22C5A` | `5AA501010302000000B50FA5` | 03 / false / 2 |
| [23:28:10](evidence/v6/final-stop-http.txt) | 2 / [STOP](evidence/v6/final-stop.jsonl) | `A55A010201000000000000000600DCE25A` | `5AA5010200030000003359A5` | 00 / true / 3 |

| DAP 已写 LCD 状态 | 内核 TX / RX（累计 B） | MCU RX 字节 / valid / accepted / rejected / ACK TX | PE2 降/升 | PE3 降/升 |
|---|---|---|---|---|
| [RX OK STOP S0](evidence/v6/stop-decoded.json) | 51→68 / 317→329 | 17 / 1 / 1 / 0 / 1 | 33/33 | 282/282 |
| [RX REJECT FWD S1](evidence/v6/forward-decoded.json) | 68→85 / 329→341 | 34 / 2 / 1 / 1 / 2 | 68/68 | 311/311 |
| [RX OK STOP S2](evidence/v6/final-stop-decoded.json) | 85→102 / 341→353 | 51 / 3 / 2 / 1 / 3 | 100/100 | 340/340 |

原始 RAM：[STOP](evidence/v6/stop.txt) · [FORWARD](evidence/v6/forward.txt) · [最终 STOP](evidence/v6/final-stop.txt)。三次均为 `T01 F06 CRC OK 17B`；CRC、格式、溢出、UART 错误、TX 超时和 LCD fault 全零。`RCC_APB1HENR=0`，GPIOC 时钟关闭。内核逐帧增加 17/12 B。日志从 404 行 275296 B 增至 407 行 277781 B，三条 JSONL 按时间拼接的 SHA-256 与板端最后三行相同。

## 截图、交接及未测项

- 使用已释放监听的进程运行原版部署文件 `main.py --shot`，仅 GET 实时状态。[截图日志](evidence/v6/shot.txt)与[板端 PNG](console.png) SHA-256 `7f4eea8e9a9d612a8a0d0743531ddadbdf8d4c9eaba4bfa473cfd8d889bc34a4`。目视确认 UART4、六键无锁、黄停红急停、TX 3 帧 / RX 36 B、ACK OK seq=2 count=3、完整 TX/RX 和「本机写入 / 对端已确认 / 车辆动作未验证」。旧 [Stage11 截图](evidence/v6/stage11-console.png)原样保留。
- [交接](evidence/v6/restore.txt)：通过控制台 `request_agv("release")` 关闭工具服务的串口，确认无人持有后再启动桌面。最后 ACK 和计数仍在，`uart_open=false` 正常。[23:29:29 复核](evidence/v6/final.txt)两服务 active、enabled；仅桌面 PID 14015 持口，内核仍为 102/353，日志未增。[延后 DAP](evidence/v6/late-decoded.json)刷新 268→347，最终 STOP S2 未变。无额外命令。
- [40 项主机自检全部通过](evidence/v6/tests.txt)，覆盖六键、超时后的单次补停、急停抢占、独占冲突、严格 ACK、C 解析及 LCD 格式。未验证手指触摸与延迟、实物坏帧/断线等负例、o5 Function Call、车辆动作或电机反馈；未独立采集物理波形。等待操作者补充 v4 STOP 成功及 FORWARD 拒绝的面板实拍。

以下为各阶段当时的状态，包含第 9 阶段事故和临时锁定记录。

# 第 11 阶段 · 2026-12-30 · UTC+8 · 换线后双向帧和 ACK 通过

**仅限未接电机、无动力台架。** 基线 `55b1a5e`，操作者再次换线；未刷写或调整保护。[入场](evidence/v5/entry.txt) SSH maixcam2-943c 192.168.137.35，两服务 active，无许可。工具服务 PID 7481 在上轮恢复时已重启，进程 TX=0，故本次实际 seq=0。后端与协议按 LF 核对提交哈希一致。[Horco 507211265640](evidence/v5/baseline.txt) 运行 BENCH v3，[基线](evidence/v5/baseline-decoded.txt) WAIT RX、RX/ACK=0。RAM 按 [map](evidence/v3/build.txt) 解码。

1. 暂停 launcher，[raw O_RDONLY 独占采集 16 s](evidence/v5/heartbeat.txt)，就绪后 DAP reset run。115200 8N1，`AGV_BENCH_V3_1` 至 `_5` 各带 CR LF，共 80 B，ttyS4 TX 34 不变，RX 145→225。[发送前](evidence/v5/pre1-decoded.txt) PE3 升/降各 256，PE2 和 MCU RX 为零。
2. [唯一一次请求及完整日志增量](evidence/v5/stop1.txt)：采集器释放后无持有者，服务按需开口。原子 mkdir `/run/pineacam-stop-once`，本机 POST `/agv/command` `{"action":"stop"}`，许可已消耗，仅 7481/fd/5 持口。HTTP 200，transport_ok=true，TX 34→51、RX 225→237。发送 `A55A0100010000000000000006006F425A`；[日志](evidence/v5/stop.jsonl) rx_raw=rx_hex=`5AA5010000010000001B3FA5`，peer_received=true，peer_ack 实际字段 acceptance=true，status=0、seq=0、rx_ok_count=1（复位后 0→1）。成功即停。
3. [即时 RAM](evidence/v5/post1.txt) / [解码](evidence/v5/post1-decoded.txt)：last_frame 逐字节相同，RX 17 B、valid/accepted/ack_tx 各 1，seq/status=0/0，拒绝、CRC、格式、溢出、UART 错误及 TX 超时全零。PE2 升降各 33，PE3 各 282。LCD `RX OK STOP`、ACC 1、ACK TX 1，fault=0；[延后复读](evidence/v5/late-mcu-decoded.txt) 一致。RAM 不是实拍。
4. 首次截图页脚仍写接收未验证。仅更新已提交的 UI `d13b5b9`，按真实 acceptance 显示确认。[只读重拍及 SHA-256](evidence/v5/updated-shot.txt) · [板端截图](evidence/v6/stage11-console.png)：目视确认 UART4 /dev/ttyS4 已打开、TX 1 帧、RX 12 B、ACK OK seq=0 count=1、最近停止、完整双帧、六键和锁定提示。旧 UART2 图另存，历史照片保留。
5. [静默](evidence/v5/quiet.txt) 后[启动 launcher](evidence/v5/restore.txt) 出现双持，重启工具服务释放其 FD。[最终](evidence/v5/final.txt) 两服务 active，仅桌面持口，进程状态清零，许可不存在。内核 51/237、日志 404 行 275296 B 保持不变。方向与急停禁用，STOP 默认拒绝。[34 项测试通过](evidence/v5/tests.txt)。

未独立测波形，未验证实物负例、触摸、o5 Function Call、电机反馈或任何车辆动作；未操作 CAN。LCD 成功状态待操作者上传实拍。以下各阶段结论及截图路径均按当时状态记录。

# 第 10 阶段 · 2026-12-30 · UTC+8 · 换线后仅启动心跳通过

操作者已换线。`v4` 是证据目录，固件仍是 BENCH v3。基于 `63b4138`，无烧录或擦写。[SSH 实机](evidence/v4/entry.txt) 192.168.137.35，沿用已知主机密钥；服务和 UI 与提交哈希一致，协议文件统一 LF 后一致。Horco CMSIS-DAP v2 `507211265640`，[SWD](evidence/v4/baseline.txt) DPIDR 0x6ba02477，ID 0x10016483，1024 KiB。RAM 按 [v3 map](evidence/v3/build.txt) 小端解码，原始字保留在同名无 `-decoded` 后缀文件。

**MC02 → PineCAM。** 暂停 launcher，GET 状态未开口。`capture_uart4.py` 只读 raw 115200 8N1，窗口延至 16 s，独占就绪后 [reset run](evidence/v4/reset.txt)。[原始分段、hex 和 ASCII](evidence/v4/heartbeat.txt)：`AGV_BENCH_V3_1` 至 `AGV_BENCH_V3_5`，每条 CR LF，共 80 B。ttyS4 TX 0→0、RX 1→81，brk 1 未增；[DAP](evidence/v4/pre1-decoded.txt) heartbeat_tx 5，PE3 降/升 256/256，与数据相符。启动串不计 ACK。[采集后](evidence/v4/paused.txt) 已无持有者。

**PineCAM → MC02。** `posix-termios` UART4。每次先查无许可，再单独 mkdir `/run/pineacam-stop-once`，向板内 `/agv/command` POST stop；两次均确认目录已消耗。首次按需开口，此后仅工具服务 PID 2137 fd 5 持口。链接含完整 HTTP JSON、日志增量及内核快照。

| 请求 | sent_hex | ttyS4 TX / RX | DAP |
|---|---|---|---|
| [seq 0](evidence/v4/stop1.txt) | `A55A0100010000000000000006006F425A` | 0→17 / 81→81 | [前](evidence/v4/pre1-decoded.txt) · [后](evidence/v4/post1-decoded.txt) |
| [seq 1](evidence/v4/stop2.txt) | `A55A010101000000000000000600269A5A` | 17→34 / 81→81 | [前](evidence/v4/pre2-decoded.txt) · [后](evidence/v4/post2-decoded.txt) |

均 HTTP 200、transport_ok=true，但 rx_raw 为空，peer_ack 和 peer_received 为 null，`no ACK`。[延后复读](evidence/v4/late-mcu-decoded.txt) PE2 降/升 0/0，PE3 256/256，RX 字节、valid、accepted、rejected、CRC、格式、overrun、UART 错误、ACK TX 全 0。last_frame 全零，seq/status 仍为初值 0，不能解释为接受。LCD RAM 仍是 WAIT RX；无本轮成功实拍，未替换 console.png。

**收尾与事件教训。** 沿用第 9 阶段后的服务端拒绝策略；先隔离桌面，再逐次核对许可、持口者、日志与计数。HTTP 200 和内核 TX 不能证明 A21 有波形。[重启工具服务释放 fd 前](evidence/v4/late.txt) agv.log 401→403 行，仅新增两次 stop。[恢复](evidence/v4/restore.txt)及[静默复查](evidence/v4/quiet.txt)两服务 active，launcher 持口，许可不存在，TX/RX 34/81、日志 403 行未再增。未测电机、CAN、动力或车辆动作。后续另行授权后同步观察 A21 TX 与 PE2 RX 波形，先确认源端是否输出，再定位中间连接或接收端；现有数据不足以判定故障点。

换线前操作者原图（只改文件名，SHA-256）：

- [HTTP 403 Bench locked: no single-use stop permit，TX/RX 0](evidence/photos/pinecam-console-locked-403.jpg) `280765823020d9c234d8c46fc693e89bc4130c9f4d9544f92d590408b28ea39e`
- [73 s WAIT RX，RX/ACK 0，PE2 0/0、PE3 256/256](evidence/photos/mc02-lcd-v3-wait-rx-73s.jpg) `8b83a3fdac69f0930903ec3107a013a40973257aa4001fdac1c71c984819d64d`

# 第 9 阶段 · 2026-12-30 · UTC+8 · 未通过

**安全事件**：解除默认监听时未先在服务端限制发送。22:02:27、22:02:47 计划 stop 各一次；22:03:19–47 又写入 100 帧。全程 [JSONL](evidence/v3/stage9/session.jsonl) seq 0–101：stop 30（上限 4）、left 20、forward 16、backward 2、right 1、estop 33。均 transport_ok=true、no ACK。不是只有两次尝试。未记录请求来源，不能归因操作者或触摸故障。内核 [TX 1734](evidence/v3/stage9/restore.txt) 与 102×17 相符，不代表线上发送、MCU 接收或车辆动作。后续 MCU 复位不能用于排除这 100 帧的影响。

已停服并加锁后恢复。[最终部署](evidence/v3/stage9/locked.txt)：桌面 6220 持口，两服务 active，TX 未再增。真机只允许单次许可 stop，先原子删除许可目录再尝试打开；其余 HTTP 403，不占序号。界面屏蔽非 stop，空闲轮询及 stop 失败不补发。未授予许可，未再次发送；保护版仅做离线测试、板端编译、哈希和 GET 核对。先前截图不代表保护版。

| 操作者提供实拍 | 结论 | SHA-256 |
|---|---|---|
| [mc02-lcd-v3-wait-rx.jpg](evidence/photos/mc02-lcd-v3-wait-rx.jpg) | LCD 实际显示已证实，V3 WAIT RX，39 s，RX/ACK 0，PE2 0/0、PE3 256/256；无 RX OK 实拍 | `2df45e005b49f3f9aabe04907a1ec9c5f34b90c1a973559637f20606b6bf57a7` |
| [pinecam-console-uart-busy.jpg](evidence/photos/pinecam-console-uart-busy.jpg) | 21:53:37，停止请求 HTTP 503，PID 3087，TX/RX 0，非成功 | `dc3b35d392805d354c1196099441583df627611413495ffcdc2c52de29914958` |

[入口](evidence/v3/stage9/entry.txt)：3087 是 launcher 子进程 main.py。板载 MaixPy 导入即启动监听，`comm.rm_default_comm_listener()` 返回 True，fd 5 消失。通过 `app.switch_app` 交给[原 launcher](evidence/v3/stage9/deploy.txt)，[5064 打开 fb0、触摸，无 ttyS4](evidence/v3/stage9/pre.txt)。用独立 Python 进程调用同一 main.Controls.touch(220,260) 按放，经 worker 和真实 HTTP 发送，非手指点击。仅 4963/fd5 持口。`--shot` 导入也会短暂启动监听，避免在收发窗口运行。[板端渲染](evidence/v3/stage9/no-ack.png) 22:03:18 TX2/RX0，非光学验证。

[PE2 偏置](evidence/v3/stage9/pull.txt)：AF4 不变，PUPDR 10/00/20/10（十六进制），各 12 次 IDR 均 800C，外部高偏置可能，不能证明来自 A21。[正常](evidence/v3/stage9/stop1.txt)和[下拉](evidence/v3/stage9/stop2.txt) TX 0→17→34，RX/brk=1/1 不变。对应 before1/after1、before2/after2 的 RAM 四桶增量 (0,0,0,820934)、(0,0,0,728314)，PE2 双沿、RX、ACK 全零。[恢复](evidence/v3/stage9/after2.txt) PUPDR=10、AFRL=B400、CR1/2/3=2D/0/1、BRR=22C、ISR=6000D0。

[只读 12 秒](evidence/v3/stage9/heartbeat.txt) 0 B。另一次[GPIO22 输入](evidence/v3/stage9/a22.txt)覆盖复位，A22 10083→60083→10083；中间 UART 检查报错符合临时 GPIO 模式。8 秒 682626 次全低，[MCU](evidence/v3/stage9/gpio-end.txt)心跳 5、PE3 256/256、IDR 800C。非连续采样，不能区分浮空、偏置、接错或板内路径。下一步保持接线，空闲同地量 P15-4 和 A22 对地电压，只回报两值，不发命令。

# 第 8 阶段 · 2026-12-30 · v3 实机（UTC+8）

**未通过。** 本阶段仅一次 stop。发送窗口内 MCU 连 PE2 起始沿都未观测到，没有证据支持修改波特率、协议或 ACK 判定。反向也未收到心跳。当前阻塞是两端信号的实际可达性，故障点未定。

## 从枚举到运行

- [PnP](evidence/v3/stage8/pnp.txt)：21:29:48 Horco FAED:4870，507211265640、CMSIS-DAP v2、COM18。热点邻居 .35 为静态项；maixcam2-943c.local 解析到 192.168.137.35，沿用 .39 主机密钥严格校验，[SSH](evidence/v3/stage8/entry.txt) 确认 wlan0、PID 3766/fd/4、115200 8N1。入口 RX 1、brk 1 不计入结果。
- [Keil 全量重建](evidence/v3/stage8/rebuild.txt)与第 7 阶段比对，四份台架源同时核对工作树。首次 1 MHz 备份超出主机 40 s 限时，改 4 MHz [重读](evidence/v3/stage8/before.txt)，整片与 v2 一致。OpenOCD `interface/cmsis-dap.cfg` 指定上述序列、SWD、`target/stm32h7x.cfg`，检查 0x10016483、1024 KiB 后[写入校验运行](evidence/v3/stage8/flash.txt)。独立[回读](evidence/v3/stage8/readback.txt)与[逐字节比较](evidence/v3/stage8/compare.txt)：13312 B 一致、首扇区尾 FF、其余未变。未改保护位。固件与整片备份仅本地保留。
- [静置一](evidence/v3/stage8/idle.txt) → [静置二](evidence/v3/stage8/quiet.txt)：RCC CR=c025，CFGR、D1/2/3CFGR、D2CCIP2R=0，HSI /1 → PCLK2 → USART10 标称 64 MHz；PRESC=0，BRR=556，约 115108 bit/s（−0.08%，非仪测）。CR1/2/3=2d/0/1，ISR=6000d0；仅在空闲确认 RXNE=0 后读 RDR=0，发送中不读。GPIOE MODER/PUPDR/AFRL/IDR=7fffffaf/10/b400/800c，PE2 AF4 上拉、PE3 AF11；EXTICR1=4400，RTSR/FTSR=c/c。仅双高桶增长，LCD 更新 61→81，无故障。

## 两个方向

1. [停服](evidence/v3/stage8/paused.txt)后用 capture_uart4.py 独占[只读 12 秒](evidence/v3/stage8/heartbeat.txt)，覆盖 reset run。MCU heartbeat_tx=5，PE3 F/R=256/256，最后沿 2551 ms，符合 80 B 预期；PineCAM 0 B，RX/brk=1/1 不变。PE3 本地采样不能证明 P15 有波形。
2. 后续[独占检查拦截](evidence/v3/stage8/loop.txt)了 [launcher PID 2875](evidence/v3/stage8/owner.txt)。[启动日志及控制器回环](evidence/v3/stage8/internal.txt)显示 21:39:53 新启动，原因未知。再次停服，TIOCM_LOOP 和 MCR 均回读，MCR 0x0b→0x1b→0x0b，内部 55aa00ff 原样返回，TX/RX +4/+4；退出时 RX 和 brk 各另增 1，可能与切回外部输入有关，不能据此认定持续低电平。已恢复 termios，以退出后的值为新基线。
3. [唯一 HTTP stop 与内核计数](evidence/v3/stage8/stop1.txt)：21:40:59，临时本机 HTTP 服务，空闲→仅 PID 3400/fd/6→释放。posix-termios、uart_id=4、seq=0，发 A55A0100010000000000000006006F425A，transport_ok=true；TX/RX/brk 4/6/2→21/6/2，rx_raw 为空，peer_ack、peer_received 均 null。延迟复查仍无 ACK。
4. [发送前](evidence/v3/stage8/pre.txt)→[发送后](evidence/v3/stage8/post.txt)运行中累计计数覆盖上述窗口：PE3:PE2 桶增量 (0,0,0,1097899)，PE2 F/R 均 0（理论各 33），ISR=0x6000d0，锁存错误、rx_bytes、valid、accepted、ack_tx 全 0，last_frame 全零。LCD 更新 126→131，WAIT RX。非连续波形捕获；无有效帧时默认 seq/status 0 不作回执。实拍待操作者，未生成新截图。

[驱动与 DT](evidence/v3/stage8/driver.txt)、[恢复复核](evidence/v3/stage8/restored.txt)、[引脚组](evidence/v3/stage8/pads.txt)：ax-apb-uart，DT 208 MHz 与 dmesg base_baud 13 MHz ×16 一致，clk_summary 未见 UART 命名项。UART4 TX/RX 是 TMS/TCK（92/93，非 pin 21/22），debugfs UNCLAIMED 仅反映 pinctrl 所有权；A21/A22 停服和开口均为 0x10003/0x10083，mux=1。未证实外部电平或实际位宽。[两服务已恢复](evidence/v3/stage8/restore.txt)，launcher PID 3437 重占串口。[离线测试](evidence/v3/stage8/tests.txt) 31 项通过。

下一步请用高阻探头同地同步看 P15-4/PE3 与 A22 的启动串，记录 A22 空闲电平；再在仪器就绪后测 A21 与 P15-3/PE2 的一次安全 stop，检查空闲高和约 8.68 µs 位宽。仅在两点不一致时沿 R74（TX）或 R72（RX）两侧定位。不据此要求换线。

---

# 第 7 阶段 · 2026-12-30 · 双向诊断

**端到端门禁未通过。** 操作者已确认共地和线缆导通。当前新证据不足以认定板间硬件损坏，也没有发现需要更改 BRR、AF 或 ACK 规则的软件根因。以下时间为 UTC+8，带 Z 的主机日志为 UTC。

## 断连前的实测基线

- [PineCAM 15:25:36](evidence/v3/pine-entry.txt)：SSH 到 .35，用既有 .39 主机密钥别名校验。4.19.125，开机约 4 分钟，两个服务 active，PID 3081/fd/6 占 ttyS4。UART2 0x04882000 IRQ7 TX/RX=0/0，CTS；UART4 0x06081000 IRQ9 TX/RX=0/1，brk=1，RTS|CTS|DTR，均报 16550A。日志已 163 行，工具和协议部署哈希与 v2 一致。已有的 break 与字节不算本阶段传输。UART2 历史仅验证本机发送，不能当作物理回环基准。
- [MCU 入口 SWD](evidence/v3/v2-at-entry.txt)：指定 Horco，核 running，DEV_ID 0x483，1024 KiB。按上阶段已部署的 [v2 map](evidence/v2/build.txt) 解码，ticks=0x414b6；PE2/PE3 下降沿 1/0，rx_bytes=1，valid=accepted=rejected=0，累计 UART 错误 0x02（FE），rx_overrun=2。v2 在检测错误和丢弃同一字节时可分别累加，不能据此认定两次 ORE。v2 启动标识会因先收到字节或错误取消，入口未采 heartbeat_tx。没有时间对齐证据将这个异常、板端 break 和某次操作关联。
- GPIOE MODER=0x7fffffaf、OTYPER=0、PUPDR=0x10、AFRL=0xb400，PE2/3 均为复用，PE2 上拉；IDR=0x800c，读数瞬间 PE3:PE2=11。这不是持续采样，不能判断浮空或静态连接。EXTICR1=0x4400，RTSR1=0、FTSR1=0xc、IMR1=0xffc0000c、PR1=0，ISER0=0x300、ISER4=0x10000000 即 IRQ 8、9、156。SPI1 CFG1/2=0x20000007/0x86420000，非 LCD 像素或文字读回。
- RCC CR=0xc025，HSI ready，HSIDIV=/1，PLL1/2/3 关闭；CFGR=0，D1/D2/D3CFGR 全 0，PLLCKSELR/PLLCFGR=0x02020200/0x01ff0000，与 SystemInit 一致。D2CCIP2R=0 选 PCLK2；AHB4ENR=0x1a、APB2ENR=0x1080、APB4ENR=0x10002，GPIOE、USART10、SYSCFG 已使能，APB1HENR=0。SCR=0，SysTick LOAD=63999。标称 HSI、HCLK、PCLK2、USART10 均 64 MHz，非仪器实测频率。PRESC=0、OVER8=0，BRR=0x22c=556，约 115108 bit/s（−0.08%）。无需改分频。
- USART10 CR1/2/3=0x2d/0/1，即 UE、RE、TE、RXNEIE 和 EIE 开，未交换、反相或启用流控。ISR=0x6200d0：REACK、TEACK、CMF、TXE、TC、IDLE 为 1，RXNE、ORE、FE、NE、PE 当时均为 0。未读取 RDR。硬件已清的错误和 RAM 锁存值需分开解释。

## 接口和控制器判读

[资料、版本、哈希和内核行号](evidence/v3/sources.txt)。Sipeed MaixCAM2 引脚图和 MaixCDK 一致：机身侧面 **6P 1.25 mm**（非以太网 FPC）的 A21 TX、A22 RX 复用字段 [18:16] 分别在 0x02302090、0x0230209c，期望 1；B0 TX、B1 RX 在 0x0230406c、0x02304078，UART2 期望 **0**。GPIO 选择才是 6。ST DS13313 Rev 4 表 8、达妙 UART 例程、240124 原理图第 2 页和 240127 管脚图第 2 页一致：CAN3 旁 P15 的 3 脚经 R72 到 PE02 RX，4 脚经 R74 到 PE03 TX。按已报 **A21→PE02、PE03→A22** 正确，勿凭针序盲换。PE2/3 的并行 TRACECLK/TRACED0 属 AF0，当前 AF4/11。调试时 DBG_CR=0x70003f 包含跟踪时钟使能，并不等于 AF0 选通。SWD 用 PA13/14；LCD PB3 AF5 时钟、PD7 AF5 数据、PE15/PD10/PB11/PB10 控制，未占用 PE2/3。

Linux 上游 v4.19 的 8250 路径在写 UART_TX 后增加 icount.tx，不采样外部焊盘。因此即便 TX +17，内部回环、错误复用、板级隔离或输出不可达仍可能使接收端无波形；计数也不能测量实际波特率。上游 TIOCM_LOOP=0x8000 可映射到 MCR[4]，需设备上读回并验证恢复。即使回环收齐本机发送的字节，也不构成 MCU 回执。H723 头文件的 USART CR1/2/3 没有专用 LOOP 位；HDSEL 为单线半双工，不当作独立 RX 自检，也未用 SWAP 改变引脚方向。

## 中断点与复测条件

[Windows PnP 和连接记录](evidence/v3/disconnect.txt)：指定 Horco 于 15:26:46 移除，15:26:47 开始的 OpenOCD 备份未找到探针；.35 随后多次 SSH 超时。故本次**新增 0/4 次 stop**，未停服、部署、烧录、回读、回环或修改保护设置。原私有备份未动，未接电机或执行动力、CAN、车辆动作。第 6 阶段的 mux、termios、PE3 波形计数与零接收均为历史，不能填作本阶段新结果。

[固件 v3](../firmware/mc02_bench/README.md) 已完成 [Keil 重建与向量核验](evidence/v3/build.txt)。[离线测试](evidence/v3/tests.txt) 31 项通过；另对生产 display.c 配厂商字库和主机替身实编，检查状态、双沿、电平、计数边界、时钟回绕和 SPI 故障。v3 未上板，没有新的 LCD RAM 或实拍（待操作者上传），console.png 仍为历史 UART2。

先恢复原调试器、台架和 .35 热点，不改 UART 接线。复测仍需取得：

1. 停 launcher 和常驻工具，核对唯一 FD；停服与开口期间运行 [只读脚本](../board/read_uart4_mux.py) 加 --compare，读取两组实际 pad、live DT、时钟、pinctrl/休眠、dmesg、termios 和可用的控制器回环。
2. 核对目标和烧前备份，再写入、独立回读 v3；用 [只读接收](../board/capture_uart4.py) 覆盖复位后心跳，留存 RAM/IDR 分桶、两沿和 LCD 文本。再以独占、一次性 stop 对齐 HTTP、内核与 RAM，成功即停。没有对齐窗口不发帧。
3. 若上述软件项均正常仍不通，由操作者同步测空闲及两端波形，先 PE3→A22 启动串，再 A21→PE2。若发端有、收端无，比较同一信号在 P15 与 R72/R74 两侧；仍需隔离时断开板间信号，分开做 A21–A22、PE3–PE2 本地回环，不并接两路 TX，不互连电源。回环不能代替板间 ACK。

---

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

部署 `main.py`、`app.yaml`、`icon.png` 到 `/maixapp/apps/toolbox_console/`，在应用父目录执行 `python3 gen_app_info.py`、`python3 /root/pineacam/bin/pin_app.py --app-id toolbox_console`，确认紧跟 `[basic]` 后 `systemctl restart launcher`。在应用目录执行 `python3 main.py --shot /root/pineacam/logs/agv-console.png`。[真机图](evidence/v5/uart2.png) 640×480，SHA-256 `b6657e0bc58e4f450cb04242e26abfa88fb54491bab61270287ec98b512038a0`。目视确认标题、UART2 本机已打开、TX 1 帧、RX 0 B、NO PEER ACK、最近写入“停止”及完整 TX 与日志相符，六键无裁切或重叠。为避免触摸触发额外发送，未启动交互 GUI。

23:44:30 复核 `launcher` 和 `pineacam-tools` 均 active，未发现后台 o5，仍为 `maix-uart`、TX 1 帧、RX 0 B，内核计数未再增加。日志与取回文件 SHA-256 均为 `46996cef16ef645a3e766b913252d64716c7f838f38b3e7d7bf80b8276b55471`。
