# MC02 BENCH v4 · STM32H723VGTx · 2026-12-30

**无电机、无动力台架。** v4 把最近一帧的判定和全部 17 B 同屏显示。PineCAM 由操作者授权开放六动作；[protocol.c](protocol.c) 与 Stage11 相同，只有完整合法 STOP 返回 00，其他合法动作（包括 ESTOP）返回 03。未引入电机、动力控制或 CAN 初始化和发送。真机逐帧对照见[第 12 阶段](../../docs/VERIFICATION.md)。

## 显示和读数

[layout.c](layout.c) 在解析主循环内每 200 ms 读取一次已分类的 `agv_last_frame`。`agv_lcd_pending` 是待画快照，[display.c](display.c) 按行完成 SPI 传输后才更新 `agv_lcd_text`。两者均为 10×21 B，每行 20 个 ASCII 字符加 NUL。沿用经哈希核对的官方 LCD 初始化、寻址及 `ascii_2412` 字库，280×240 横屏，字形 12×24，左右各留 20 px。待收时可见 WAIT RX、字节数、CRC 错误、PE3 边沿；复位后最多 5 条 `AGV_BENCH_V4_1` 至 `_5`（CR LF）为启动诊断，独立于 ACK。

- 第 1–3 行：版本、接受或拒绝、动作和十进制序号 S、十六进制 type/flags、CRC OK 和长度。T01 F06 表示速度帧及其标志，不表示获准运行。
- 第 4–6 行：按线上字节顺序，每行 6 / 6 / 5 B，保留起始、CRC 小端和尾字节，无轮播。坏尾、坏 CRC 或截断不替换前一条完整帧，CRC OK 只指屏上该帧；错误合计另计。CRC 通过但版本或字段错误的完整帧显示 REJECT BAD。
- 第 7–10 行：RX 有效帧（00 和 03）、ACK 发送完成数、ACC 接受、REJ 拒绝、PE2 的 H/L 与 F/R 降升沿、ERR 合计、UP 秒数。超过六位的计数显示 `++++++`，DAP 可读原计数。PE3、RX 字节、时间戳和 UART 错误等保留在 RAM。LCD 文本反映 SPI 写入，不能代替实拍。

## 构建和 Flash

按下方 v2「资料和构建」使用隔离的 `../_repos/agv-fw-bench` 和 `CtrBoard-H7_LCD`，执行当前 [prepare.py](prepare.py) 后在副本 `src/代码/MDK-ARM` 执行 `UV4.exe -r BENCH.uvprojx -t BENCH -o build-v4.log`。只构建 BENCH。ArmClang 6.24，0 错误、0 警告，Code 8240、RO 5576、RW 4、ZI 27892，RAM 0x6CF8 / 0x20000。仅 startup、system、bench、protocol、layout、display 六个对象；FDCAN 只见启动文件默认入口。IRQ 8 / 9 / 156 分别为 0x08000641 / 0x08000699 / 0x08000B41，与向量表相符。

[原始双备份及 v3 产物](../../docs/evidence/v6/preflight.txt)已复核；[构建日志、哈希和符号](../../docs/evidence/v6/build.txt)同时记录协议和字库文件原始字节与 LF 归一化值。实机 ID 0x10016483，1024 KiB。[烧录](../../docs/evidence/v6/flash.txt)覆盖 0x08000000–0x080035FF，首扇区其余为 FF；[独立回读](../../docs/evidence/v6/readback.txt)和[整片比对](../../docs/evidence/v6/compare.txt)证实从偏移 0x20000 起其余 917504 B 保持原样。v4 产物、私有整片镜像在 `../_repos/agv-mc02-v4-20261230`，不入库。

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `BENCH.hex` | 38931 | `c492b92880995a7b521ae80194392b45d0aecb7d758b4ab803a44f3c6f5f72e3` |
| `BENCH.axf` | 62604 | `c9f6010928aabb69cbe8e80aa417c607ef3481beb45d100129674f1a96a020aa` |
| `BENCH.map` | 118926 | `83f89cc32d89bab2cdd13df16f30c71a40af9cd5bf382cca447996c14d25f8ef` |
| `after.bin` | 1048576 | `88a1152f78c4909968548e75c77518a6c18fa27bf28bbcbca375b3c2f58eda54` |

<details>
<summary>v4 DAP 符号（小端，地址只适用于上表构建）</summary>

| 符号 | 地址 | 字节 |
|---|---|---:|
| `ticks` | `0x24000cf0` | 4 |
| `agv_ack_tx` | `0x24000068` | 4 |
| `agv_heartbeat_tx` | `0x2400006c` | 4 |
| `agv_idr_samples` | `0x24000070` | 16 |
| `agv_last_frame` | `0x24000080` | 17 |
| `agv_last_seq` | `0x24000091` | 1 |
| `agv_last_status` | `0x24000092` | 1 |
| `agv_lcd_bytes` | `0x24000094` | 4 |
| `agv_lcd_fault` | `0x24000098` | 4 |
| `agv_lcd_max_line_ms` | `0x2400009c` | 4 |
| `agv_lcd_ms` | `0x240000a0` | 4 |
| `agv_lcd_pending` | `0x240000a4` | 210 |
| `agv_lcd_ready` | `0x24000178` | 4 |
| `agv_lcd_text` | `0x2400017c` | 210 |
| `agv_lcd_updates` | `0x24000250` | 4 |
| `agv_pe2_edge_ms` | `0x24000254` | 4 |
| `agv_pe2_falls` | `0x24000258` | 4 |
| `agv_pe2_rises` | `0x2400025c` | 4 |
| `agv_pe3_edge_ms` | `0x24000260` | 4 |
| `agv_pe3_falls` | `0x24000264` | 4 |
| `agv_pe3_rises` | `0x24000268` | 4 |
| `agv_rx_accepted` | `0x2400026c` | 4 |
| `agv_rx_bytes` | `0x24000270` | 4 |
| `agv_rx_crc_err` | `0x24000274` | 4 |
| `agv_rx_format_err` | `0x24000278` | 4 |
| `agv_rx_frames_valid` | `0x2400027c` | 4 |
| `agv_rx_overrun` | `0x24000280` | 4 |
| `agv_rx_rejected` | `0x24000284` | 4 |
| `agv_tx_timeout` | `0x24000288` | 4 |
| `agv_uart_error_flags` | `0x2400028c` | 4 |
| `agv_uart_last_isr` | `0x24000290` | 4 |

</details>

以下为历史记录，旧构建地址不可混用。

---

# MC02 BENCH v3 · STM32H723VGTx · 2026-12-30

**第 11 阶段 · 双向通过（无电机、无动力）**。沿用 v3，未重刷。换线后 5 条心跳均收到；唯一 STOP seq 0 对应 PE2 降/升各 33，RX 17 B、有效/接受/ACK TX 各 1，PE3 降/升各 256→282。LCD 写出 `RX OK STOP`，未取得成功实拍。[RAM](../../docs/evidence/v5/post1-decoded.txt) · [实收 ACK](../../docs/evidence/v5/stop.jsonl) · [验证范围](../../docs/VERIFICATION.md)。实物负例、电机反馈、车辆动作与 o5 Function Call 未测。以下为历史记录。

**第 10 阶段 · 换线后**：仅 reset run。PE3 降/升 256/256，[PineCAM 实收 5 条启动串](../../docs/evidence/v4/heartbeat.txt)，共 80 B。两次许可 stop（seq 0、1）内核 TX +34、RX +0；[DAP 复查](../../docs/evidence/v4/late-mcu-decoded.txt) PE2 0/0，RX、有效、接受、拒绝、错误、ACK TX 全 0，LCD RAM 仍为 WAIT RX。[73 秒实拍](../../docs/evidence/photos/mc02-lcd-v3-wait-rx-73s.jpg)来自换线前。保留一次一许可，下一步另行授权后同步测 A21 和 PE2；[完整记录](../../docs/VERIFICATION.md)。

**第 9 阶段**：沿用 v3，未重刷。操作者[实拍 WAIT RX](../../docs/evidence/photos/mc02-lcd-v3-wait-rx.jpg)，无成功照片。运行中 DAP 仅改 GPIOE PUPDR[5:4]，01→00→10→01 均读 IDR=800C；第二次计划 stop 保持 10，PE2 F/R=0/0，已恢复 01、AF4。PE3 心跳 F/R=256/256 时 A22 GPIO 采样全低。另有越界串口写入，见[第 9 阶段事件](../../docs/VERIFICATION.md)。

**第 8 阶段已上板。** [重建](../../docs/evidence/v3/stage8/rebuild.txt)与第 7 阶段 AXF、HEX 一致。[整片回读](../../docs/evidence/v3/stage8/compare.txt)通过。5 条启动串对应 PE3 F/R=256/256；唯一一次 stop 前后 PE2 F/R=0/0。LCD RAM 为 `AGV BENCH V3 / WAIT RX`，刷新 126→131，fault=0；面板实拍待操作者。见[前](../../docs/evidence/v3/stage8/pre.txt)、[后](../../docs/evidence/v3/stage8/post.txt)快照。

[构建、向量、源文件和哈希](../../docs/evidence/v3/build.txt) · [寄存器与验收状态](../../docs/VERIFICATION.md) · [资料索引](../../docs/evidence/v3/sources.txt)。构建方法沿用下面 v2 的隔离副本与厂商 LCD 例程，日志文件名改用 `build-v3.log`。Keil ArmClang 6.24，0 错误、0 警告；Code 7792、RO 5508、RW 4、ZI 27892；RAM 区 0x6cf8 / 0x20000。Intel HEX 连续 13,312 B，0x08000000–0x080033ff；IRQ 8/9/156 的三个向量均与本次 map 一致。只链接启动、SystemInit、bench、protocol、display。协议和停止判定未改，FDCAN 只剩启动弱入口。

- PE2 AF4、PE3 AF11 保持全双工。SYSCFG 所选 EXTI2/3 同开上升沿、下降沿，优先级 8 低于 USART10 的 5。H723 每条 EXTI 线只有一个 PR1 待定位，在 ISR 按 IDR 区分方向，保存最后一次边沿的开机毫秒数。中断延迟或合并可能丢沿或错分；不以计数代替逻辑分析仪。
- 主循环和等待 UART TXE/TC 时反复读取 GPIOE IDR，按 (IDR >> 2) & 3 累计 agv_idr_samples[0..3]，高位 PE3，低位 PE2；索引 0、2 表示 PE2 低。按 uint32 模差比较两次快照。非固定频率，LCD 扫描时可能暂停轮询；EXTI 独立工作。agv_uart_last_isr 仅保留最后一次中断入口状态，agv_uart_error_flags 累计硬件错误掩码。不要用 DAP 读 RDR。
- 标题 AGV BENCH V3。10 行显示当前状态、RX BYTES、ACK TX、OK/ACC（有效/接受）、RJ/ERR（拒绝/错误）、PE2 和 PE3 的 H/L 与 F/R（降/升）、SEQ/STATUS、运行秒数。并排数字超过六位显示 ++++++，RAM 中仍有完整计数。agv_lcd_text 仅代表 SPI 写完的行，不是像素读回。
- 启动最多 5 条 ASCII 标识 AGV_BENCH_V3_1 至 _5（各以 CR LF 结尾），发生接收或错误后中止，非 ACK。115200 8N1 空闲高，按每字节起始 0、8 位低位先行、停止 1 逐位统计：5 条共 80 B 应各有 256 次升、降沿；seq=0 的本项目 stop 应各有 33 次。不得把理论值当实测。

---

# MC02 BENCH v2 · STM32H723VGTx · 2026-12-30

**已写入并独立回读。** [当前验证](../../docs/VERIFICATION.md)和[完整符号及哈希](../../docs/evidence/v2/build.txt)。板端 LCD 驱动在运行，DAP 读取为 `WAIT RX`，无真实 ACK，实拍待操作者上传。下面的 v1 地址、构建命令和哈希只适用于 6164ab1。

## 资料和构建

实际在 `F:/desk/study/04_硬件与器件资料/damiao/dm-mc02-master/dm-mc02-master`，不是省略 damiao 的旧路径。`2D图纸/LCD模块/QT169-TSC12PG01.pdf` 第 2–3 页给出 240×280、SPI4W1L、ST7789 系列及 ST7789V2 标注；同目录有 ST7789V2 规格书与 DM_TFT-V1.1 模块图。这是配套模块资料，未读实装面板 ID。接线依据主板原理图 U13 与 MC02 例程，不套用模块图上的旧主控端口名。

- `例程/CtrBoard-H7_LCD`：`Core/Inc/main.h`、`Core/Src/{gpio,spi,main}.c` 和 `User/{lcd.c,lcd.h,lcdfont.h}`。`USE_HORIZONTAL=2`，硬件 SPI1，仅 TX，MSB 先出，CPOL 高、第一沿、8 bit、软件 NSS、分频 8。`CtrBoard-H7_UART/Core/Src/usart.c` 确认 PE2 AF4 RX、PE3 AF11 TX。
- `02_电赛与机器人/视觉与电机/dm-mc02-master/dm-mc02-master/例程/CtrBoard-H7_IMU_LCD` 使用相同 GPIO、SPI 模式和相同 SHA-256 的 lcd.c；字体文件整体不同，选独立 LCD 例程。`03_嵌入式项目/dm02_bsp/damiao_mc02_bsp-main` 的 dm02_test 与 dm02_test_pure 的 `User_File/2_Device/BSP` 仅见 BMI088、Buzzer、Key、Power、W25Q64JV、WS2812，未找到可替代的 LCD 驱动；其 ref 图纸供核对。

仅在隔离副本生成。使用现有 `../_repos/agv-fw-bench` 或从 agv-fw 复制一份干净的同名工程，保留 `src/代码`，不复制旧输出、日志和 .git。仓库根目录下 PowerShell：

```powershell
$lcdExample = 'F:/desk/study/04_硬件与器件资料/damiao/dm-mc02-master/dm-mc02-master/例程/CtrBoard-H7_LCD'
python firmware/mc02_bench/prepare.py ../_repos/agv-fw-bench $lcdExample
if ($LASTEXITCODE -ne 0) { throw 'BENCH preparation failed' }
Push-Location '../_repos/agv-fw-bench/src/代码/MDK-ARM'
try {
    $keilBuild = Start-Process -FilePath 'D:\keli5\UV4\UV4.exe' -ArgumentList '-r BENCH.uvprojx -t BENCH -o build-v2.log' -WindowStyle Hidden -Wait -PassThru
    Get-Content build-v2.log
    if ($keilBuild.ExitCode -ne 0) { throw 'Keil build failed' }
} finally { Pop-Location }
```

[prepare.py](prepare.py) 校验两份厂商输入的原始字节 SHA-256，提取官方 `LCD_Init`、`LCD_Address_Set` 和 `ascii_2412` 到本地 `dm_lcd.inc`，不匹配即停止。只拷贝本仓库台架源并替换目标组，禁用工程用户钩子。生成文件、固件、整片备份和厂商源码不提交。

## 显示与串口

| 信号 | 管脚 | v2 实现 |
|---|---|---|
| SPI1 SCK / MOSI | PB3 / PD7 AF5 | HSI 64 MHz → per_ck → SPI1，标称 8 MHz；不用 SWO、MISO 或 DMA |
| CS / DC | PE15 / PD10 | BSRR 单引脚置位与清零，保留 GPIOE AFRL 的 UART 配置 |
| RES / BLK | PB11 / PB10 | 低复位 100 ms、释放 100 ms、开背光 100 ms；使用 SysTick 并消费 RX |
| USART10 RX / TX | PE2 / PE3 | 原 115200 8N1、无流控；附加被动 EXTI2/3 下降沿计数，优先级 8 低于 USART10 的 5 |

[display.c](display.c) 保留 11h 退出睡眠、等待至少 120 ms、36h=70h、3Ah=05h、B2/B7/BB/C2/C3/C4/C6/D0/E0/E1、21h、29h。横屏 280×240，2A 列加 20、2B 行、2C 写 RGB565，高字节先发。按官方 `LCD_ShowChar` 的每行两字节、低位在左取 12×24 点阵。20 列 × 10 行，文字 x=20…259、y=0…239，数字右对齐，保留完整 uint32。标题、状态、RX 字节、有效、接受、拒绝、错误合计（CRC、格式、溢出、TX 超时）、ACK TX、最近 seq/status 和开机秒数。首帧前显示横线；无数据 WAIT RX，未分类 RX DATA 或 LINK ERROR，分类后按最近一帧显示 RX OK STOP / RX REJECT。

每 200 ms 取快照，仅改动的文字行重画，每次循环最多发一条扫描线（560 B + 11 B 窗口）；无整屏帧缓存。SPI 每笔等 TXP/EOT 有 5 ms 超时，故障锁存并停更，UART 继续工作。`agv_lcd_ready` 表示初始化写完，`agv_lcd_text` 为已传输行的 RAM 副本，`agv_lcd_updates` 只计完成且有改动的轮次，另有 bytes、ms、max_line_ms、fault。均不等同于像素回读或实拍。

[bench.c](bench.c) 每次复位后仅在头 3 秒自 750 ms 起每 450 ms 最多发 5 条 `AGV_BENCH_V2_1\r\n` 至 `_5\r\n`；一旦观察到 RX 或接收错误即取消后续标识。`agv_heartbeat_tx` 在 TC 后计数，与 `agv_ack_tx` 独立。[protocol.c](protocol.c) 未变，仅接受完整合法 stop。无运动输出。

ArmClang 6.24 重构建 0 错误、0 警告；Code 7408、RO 5476、RW 4、ZI 27860。map 的 RAM 区 0x6cd8 / 0x20000，含 16 KiB 栈、560 B 行缓存和两份 210 B 文本。静态调用图 292 B + Unknown，不作最坏栈深保证。唯一输入对象为 startup、system、bench、protocol、display；无 HAL 外设库、ADC、IMU、RTOS、旧主循环、电机或 CAN 发送，FDCAN 只保留启动弱入口。运行时 RCC_APB1HENR=0，GPIOC 时钟关闭，未驱动 PC13/14。

---

# 历史 v1 · MC02 BENCH · STM32H723VGT6 · 2026-12-30 离线构建

复制 `../_repos/agv-fw` 到 `../_repos/agv-fw-bench`（排除 .git、旧 DM_AGV 输出和日志）。从工具仓库执行 `python firmware/mc02_bench/prepare.py ../_repos/agv-fw-bench`，在副本 `src/代码/MDK-ARM` 执行 `D:\keli5\UV4\UV4.exe -r BENCH.uvprojx -t BENCH -o build.log`。仅构建，禁用用户钩子。ArmClang V6.24，退出 0，0 Error(s), 0 Warning(s)。Code 3556、RO 732、RW 0、ZI 26816。vendor 文件和二进制留在本地。

BENCH.lnp 仅 startup_stm32h723xx、system_stm32h7xx、bench、protocol。无旧 main、RTOS、Control_Task、SBUS、电机、CAN 初始化或发送。FDCAN 仅启动弱入口 0x08000397。HEX 偏移 0x2B0（IRQ156）D1 07 00 08 对应 bench.o 的 USART10_IRQHandler 0x080007D1。PC13/14 安全电平未确认，保持复位默认，不驱动 GPIOC。

bench.c：HSI 64 MHz、SysTick 1 ms，PE2 AF4 RX / PE3 AF11 TX，115200 8N1 无流控，NVIC 优先级 5，256 槽环形队列，溢出丢弃积压重同步。栈 16 KiB。protocol.c：间隔 ≥20 ms 在下一字节清除残帧。valid 仅 00/03；accepted 仅 00，rejected 含 01/02/03。ack_tx 在 TC 后增加。无 DMA、未启用 D-cache，volatile AXI SRAM，主循环消费后 DSB；下列地址来自构建 map，实物读值见下文。

## BENCH/ 产物（字节、SHA-256）和 map 全局符号

```text
BENCH.axf 38552 B2930D2F57C15DB0AC597AE24FF42D1FBC296C48B61639713E6F9FA893034AD8
BENCH.hex 12111 5BD8721952453C7B6F9A3ED5FF1F20FFB53DBAEBEF5A82D5D817B7940DEA7DB6
BENCH.map 86160 8923C025D1F1689AAF211695CA909D56FB9342435A81151F726712FF2FD817C6
    agv_ack_tx                               0x24000060   Data           4  protocol.o(.bss.agv_ack_tx)
    agv_last_frame                           0x24000064   Data          17  protocol.o(.bss.agv_last_frame)
    agv_last_seq                             0x24000075   Data           1  protocol.o(.bss.agv_last_seq)
    agv_last_status                          0x24000076   Data           1  protocol.o(.bss.agv_last_status)
    agv_rx_accepted                          0x24000078   Data           4  protocol.o(.bss.agv_rx_accepted)
    agv_rx_bytes                             0x2400007c   Data           4  bench.o(.bss.agv_rx_bytes)
    agv_rx_crc_err                           0x24000080   Data           4  protocol.o(.bss.agv_rx_crc_err)
    agv_rx_format_err                        0x24000084   Data           4  protocol.o(.bss.agv_rx_format_err)
    agv_rx_frames_valid                      0x24000088   Data           4  protocol.o(.bss.agv_rx_frames_valid)
    agv_rx_overrun                           0x2400008c   Data           4  bench.o(.bss.agv_rx_overrun)
    agv_rx_rejected                          0x24000090   Data           4  protocol.o(.bss.agv_rx_rejected)
    agv_tx_timeout                           0x24000094   Data           4  bench.o(.bss.agv_tx_timeout)
```

## 第 5 阶段 · 台架实测（2026-12-30）

Horco CMSIS-DAP v2 / SWD 读到 DPIDR `0x6ba02477`、DEV_ID `0x483`、STM32H72x/73x 单区 1024 KiB。H723VGT6 是工程目标，系列 ID 不能独立确认完整料号。原 Flash 私有双备份一致，与旧 DM_AGV.hex 不同。OpenOCD 写入并验证上述 BENCH.hex 的 4288 字节，复位运行后整片回读，HEX 覆盖处零差异。见[烧录日志](../../docs/evidence/mc02-flash.txt)和[哈希及比对](../../docs/VERIFICATION.md)。

PineCAM UART4 A21 TX → PE2 RX、A22 RX ← PE3 TX，115200 8N1。单次 stop 后内核 TX +17、RX +0，无 ACK；[SWD 读数](../../docs/evidence/mc02-ram-after-stop.txt)显示 RX 字节、有效帧、接受、拒绝、错误、超时和 ACK 均为 0，last_frame 全零。未验证波形、实物负例、触摸延迟、o5 调用或车辆动作；未接电机，保留历史 UART2 截图。
