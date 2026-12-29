# PineaCam Toolbox

给松果 CAM（PineaCam）板载 **CPM Harness / MiniCPM-o 5** 用的自定义 HTTP 工具包。模型负责听懂目标、选工具、生成参数；板端本地服务负责确定性执行，并把短回执交回模型口播。

> 当前证据等级：**真机验证到工具服务与板载界面这一层**。松果 CAM 已从 `modelbest-suite 1.0.6` 官方 OTA 到 `1.1.14`，服务在板上运行；`/health`、`/servo`、`/photo`、`/sysinfo` 均实际返回 HTTP 200，板载「外设工具包控制台」GUI 已在真机运行并每秒读取板卡状态。O5 Harness 已真实连上实时会话并完成一轮语音应答，但**尚未录到模型主动 Function Call 调用自定义工具的那一拍**；真实舵机是否随角度摆动也需接了舵机后目视/录像确认，不能把 PWM HTTP 200 写成机械动作已验证。

## 这个作品解决什么

只说一句话就能让 Agent 操作板子周围的小硬件：

| 对模型说的话 | 模型选择的工具 | 本地动作 | 交给模型的结果 |
|---|---|---|---|
| “把舵机转到 90 度” | `set_servo`，`angle=90` | 校验 0–180°，算 50Hz PWM 占空比并下发 | `已把舵机转到 90 度` |
| “拍一张门口的照片” | `take_photo`，`tag=门口` | 用松果 CAM 摄像头拍一帧并存 JPEG | JPEG 的板端路径 |
| 查询板卡状态 | `get_board_status` | 读取开机时长、可用内存、SoC 温度、负载 | JSON 读数 |
| 对接其它 Agent | `MCP` / 其它框架 | 参考 `tools.custom.http` 契约转接 | 可运行示例的起点 |

这是一个 **工具集成（Tool Integration）** 作品：MiniCPM-o 5 在现有 CPM Harness 里真实承担理解与工具选择；不是把模型输出只打印在屏幕上，也不是用模型直接写驱动。

## 工作原理

```text
人说口语目标
      │
      ▼
CPM Harness ── 前台 MiniCPM-o 5：看/听/说 + Function Call
      │  POST JSON 参数到 tools.custom.http.url
      ▼
127.0.0.1:8000  board/tools_server.py  （标准库 HTTPServer，单线程纯本地，保证 MaixPy 在主线程初始化）
      ├── /servo     PWM 舵机        ──► 纯文本执行回执 ──┐
      ├── /photo     MaixPy 摄像头   ──► JPEG 路径 ──────┤ 回填给模型 → 口播/下一步
      ├── /sysinfo   板卡状态        ──► JSON 读数 ───────┤
      ├── /health    存活探针        ──► {"ok": true}     ┘
      └── /exec      默认关闭，须显式 ALLOW_EXEC=1
```

`board/o5_tools_snippet.json` 给每个工具声明 `name`、`description`、`url` 与 JSON Schema 参数；`merge_o5_config.py` 把这些声明幂等合并进 `/root/o5_config.json`，不覆盖、不手改 OTA 管理的 `/maixapp/modelbest/`。

## 用到的硬件与模型

- **硬件**：松果 CAM / MaixCAM2（AX630C），Python 3、MaixPy。舵机可选，默认信号 `A31 / PWM7`；摄像头、屏幕与扬声器为板载。
- **模型**：CPM Harness 前台 MiniCPM-o 5（全模态实时看听说 + Function Call）。本仓库不调用 MiniCPM-V / OCR / TTS。
- **Harness 工具协议**：`tools.custom.http`。调用方是板载 Agent，工具执行方是我们的本地 HTTP 服务。
- **凭证**：仓库不含任何 API Key 或个人凭证。绑定后的预装应用和 O5 Harness 可直接使用；自行创建的密钥只放在本机环境变量或板端权限为 600 的私有文件，不提交、不贴群。

## 快速部署（板上）

在电脑端确认 `ssh root@<BOARD_IP>`（默认密码 `sipeed`，或已装公钥）能登录。板上联网并完成扫码绑定后，把 `board/` 的四个文件放到 `/root/pineacam/`：

```bash
# 电脑端 bash 示例；PowerShell 用 scp 同理
BOARD=root@<BOARD_IP>
ssh "$BOARD" 'mkdir -p /root/pineacam/bin /root/pineacam/logs /root/pineacam/shots'
scp board/tools_server.py "$BOARD":/root/pineacam/bin/
scp board/install_tools.sh board/merge_o5_config.py board/o5_tools_snippet.json "$BOARD":/root/pineacam/
ssh "$BOARD" 'bash /root/pineacam/install_tools.sh install'
```

`install_tools.sh` 会优先用 systemd 起 `pineacam-tools.service`（无 systemd 则 `nohup`），并访问 `/health` 验证监听。默认只绑定 `127.0.0.1:8000`。systemd 单元显式带上板端 MaixPy 所需的 `LD_LIBRARY_PATH=/usr/local/lib:/usr/lib:/opt/lib:/opt/usr/lib:/soc/lib`（与官方 `maixvision-server`、`launcher` 一致）；漏掉它会让 `/servo` 导入 `maix` 时报 `libonnxruntime.so.1` 找不到，而 `/sysinfo` 仍然正常，看起来像“部分工具坏了”。

**接进 Harness（先退出，再改，再重启）**：

1. 在板子屏幕上先从首页退出 O5 Harness。否则退出时可能写回旧设置，覆盖刚改的配置。
2. 执行合并脚本：

```bash
ssh "$BOARD" 'python3 /root/pineacam/merge_o5_config.py --app-dir /maixapp/modelbest/current/apps/map_omni_cam2 --snippet /root/pineacam/o5_tools_snippet.json'
```

3. 回首页进入 **O5 Harness → 开始**，让它重启读取配置。启动日志会列出被跳过的工具；如果工具没出现，先看该日志与 `tools.custom.http` 的 `foreground` / `background` 声明。

`merge_o5_config.py` 首次会整份复制 `config.example.json` 成 `/root/o5_config.json`；已有配置时先写带时间戳的 `.bak-*` 再原子替换，同名工具更新而不是重复追加。支持 `--dry-run`。我们发布的是工具片段，**不发布你的配置与凭证**。

## 配置与安全开关

`tools_server.py` 读环境变量；systemd 单元的 Environment 可按需加：

| 变量 | 默认 | 含义 |
|---|---|---|
| `HOST` | `127.0.0.1` | 保留回环绑定；不要随手暴露到局域网 |
| `PORT` | `8000` | 本地 HTTP 端口，改后同时改 snippet URL |
| `SERVO_PIN` | `A31` | 舵机信号脚，先确认复用与外部供电 |
| `SERVO_PWM_ID` | `7` | 对应 PWM 通道 |
| `SERVO_HZ` | `50` | 舵机帧频 |
| `SERVO_MIN_DUTY` / `SERVO_MAX_DUTY` | `2.5` / `12.5` | 百分比占空比两端；按实际舵机标定 |
| `SERVO_DRYRUN` | `0` | 设为 `1` 只返回本应下发的回执，不碰 PWM，适合先验链路 |
| `TOOLS_TOKEN` | 空 | 非空时 POST 必须带 `X-Auth: <token>`；避免把 token 写进公开仓库 |
| `ALLOW_EXEC` | `0` | `/exec` 的显式开关；默认关闭，开启等于允许被调用方在工作站执行 shell 命令 |

`/exec` 只应留在受信任的本机实验环境；若不需要，可以把 handler 删除而不影响其它工具。公网部署应加认证、网络隔离与速率限制，本项目默认只在板子回环口使用。

## 工具声明

- `set_servo`：前台 o5 可用，参数 `angle` 为 0–180 整数。`duty = MIN + (MAX - MIN) * angle / 180`。例如 90° → `2.5 + 10 × 0.5 = 7.50%`。
- `take_photo`：前台/后台声明为 true，但验收只使用前台直调路径；标签截前 16 字符，保存到 `/root/pineacam/shots/<时间>-<标签>.jpg`。拍照结束在 `finally` 里 `cam.close()`，避免 `AX_POOL`。
- `get_board_status`：仅 `background: true`，前台 o5 不会直接看到它。需要后台委派开启且后台模型支持工具调用；返回 `uptime_s`、`mem_available_mb`、`soc_temp_c`、`load`，读不到的字段不编造，附 `note`。
- `/health`：GET/POST 皆可，返回 JSON 存活标记。

## 板载界面：Toolbox Console

配套板载 MaixPy 应用在 `app/toolbox_console/`：640×480 一屏显示工具服务在线状态、真机 SoC 温度／可用内存／运行时长／1 分钟负载、三类工具卡片，以及从 `tools/logs` 读取的最近一次调用记录。每秒自动刷新，点屏幕立即刷新；不占用摄像头和麦克风，界面只用 HTTP 读本机数据。

![板载控制台在松果 CAM 上由 MaixPy 实际渲染的 640×480 画面](docs/console.png)

*上图不是 Pillow 概念图：它由板上 `main.py --shot` 用 MaixPy 字体与绘图 API 在当前真机渲染后取回；截图时间为 2026-12-29 22:40:49 CST。*

```bash
# 电脑端推送应用（<BOARD_IP> 用板子的 Wi-Fi IP）
scp -r app/toolbox_console root@<BOARD_IP>:/maixapp/apps/
ssh root@<BOARD_IP> 'python3 /maixapp/apps/gen_app_info.py && systemctl restart launcher.service'
```

之后在板子首页能找到「外设工具包控制台」，点开即上屏。也可 SSH 生成一次真实渲染截图：

```bash
ssh root@<BOARD_IP> 'cd /maixapp/apps/toolbox_console && python3 main.py --shot /root/pineacam/logs/toolbox-console.png'
```

应用会显示 `AGENT TOOLS ONLINE`（服务 `/health` 正常）或 `OFFLINE`；温度等来自 `/sysinfo`，不是写死的示例数字。`app/toolbox_console/main.py` 只依赖标准库与板载 `maix`，截图模式不打开显示设备，GUI 模式不调用摄像头。

## 已验证结果

### 真机（松果 CAM，2026-12-29 CST）

| 项目 | 实际观察 |
|---|---|
| 系统与模型底座 | `/boot/ver` = `maixcam2-2026-11-20-maixpy-v4.12.6`；`boot.py status` 显示 `modelbest-suite` 从 1.0.6 OTA 到 1.1.14（官方 stable 包）；`o5-harness-rs`、`config.example.json` 到位 |
| 工具服务 | `pineacam-tools.service` active；`127.0.0.1:8000` 仅监听回环；`GET /health` → HTTP 200 `{"ok": true, ...}` |
| 舵机工具 | `POST /servo {"angle":90}` → HTTP 200 `已把舵机转到 90 度`；30°、45°、180° 调用也成功返回；这是板端 MaixPy PWM 路径已跑通，未接实物舵机确认摆动 |
| 拍照工具 | O5 headless 停止、无其他摄像头占用时，`POST /photo {"tag":"toolbox-realfirst"}` → HTTP 200；返回路径下生成 17,583 字节 JPEG（原图在板上，不公开上传） |
| 系统状态工具 | `POST /sysinfo {}` → HTTP 200 JSON：实测如 `{"uptime_s": 5542, "mem_available_mb": 296, "soc_temp_c": 31.4, "load": [5.246..., ...]}` |
| o5 接入配置 | 合并脚本从官方 `config.example.json` 创建 `/root/o5_config.json`，写入 `set_servo`、`take_photo`、`get_board_status` 三项，原有 foreground `omni/5/video` 保持 |
| O5 Harness 真实会话 | 官方 release `main.py --headless` 启动，日志出现 WebSocket 已连接、`session.created`、`Ready`，麦克风与回放启动；环境里的声音被实时模型应答了一轮，证明绑定与实时链路可用 |
| 模型调用工具 | 尚未捕捉到 Function Call → `/servo` 的新日志；已邀请人声指令但当时只收到环境声音。此项如实标为待复现，不拿手工 HTTP 测试冒充模型调用 |
| 板载 GUI | `timeout 4 python3 main.py` 真机跑满 4 秒后由超时结束（exit 124，无异常输出）；同时 `tools.log` 出现每秒一次的 `/sysinfo` 调用，证明界面循环、刷新和板端服务真实工作；随后已恢复 `launcher.service` |
| 应用注册 | `gen_app_info.py` + `pin_app.py` 将 `toolbox_console` 放到首页基本区之后，launcher active；可在板上打开 |

### 电脑端 dry-run

不接板、不联网时用 `SERVO_DRYRUN=1` 启动**同一个** `board/tools_server.py`：

```text
GET  /health            -> HTTP 200  {"ok": true, "ts": ...}
POST /servo {"angle":90}-> HTTP 200  演练回执，duty=7.50%
POST /sysinfo {}        -> HTTP 200  非板环境返回 {"note": "部分指标读不到"}
```

仓库自带回归在电脑端跑通 9 项：

```bash
python -m unittest discover -s tests -v
```

- `tests/test_http_dryrun.py`：临时空闲端口启动真实服务，断言健康、90° 与限幅后的占空比回执、sysinfo 的 JSON 行为、未知路由 404、坏 JSON 400、`/exec` 默认关闭。
- `tests/test_merge_config.py`：在临时目录跑真实合并脚本两次，核对首次复制、幂等、同名更新去重、保留无关工具和备份生成。

### 真机踩的坑，都已在仓库修复

- systemd 单元漏了 MaixPy 的运行库路径：`/servo` 导入 `maix` 时报 `libonnxruntime.so.1` 找不到，而 `/sysinfo` 正常。`install_tools.sh` 现显式设置 `LD_LIBRARY_PATH=/usr/local/lib:/usr/lib:/opt/lib:/opt/usr/lib:/soc/lib`，与官方 `maixvision-server`/`launcher` 一致。
- `ThreadingHTTPServer` 的工作线程首次调用 `maix.pwm.PWM` 会报 `ValueError: signal only works in main thread of the main interpreter`。工具频率低，改为单线程 `HTTPServer`，让 MaixPy 在进程主线程初始化。
- 板上的 MaixPy 构造函数要求 `pwm.PWM(freq=...)` 为 int；旧代码把 `SERVO_HZ` 解析成 float，传 50.0 报 incompatible constructor arguments。现按整数解析，真机 90°/30°/45°/180° 均返回 200。
- 板端 `image.string_size(text, font=F_SMALL)` 返回真实像素宽（如 `PINEACAM TOOLBOX` 为 150px，而字符估算只有约 114px），控制台右侧标签改用实测宽度对齐，真机截图不再被裁切。
- 板子 OTA 前只有 `1.0.6` 旧 Python 应用，`/maixapp/modelbest/current` 是直接指向 release 的符号链接；安装配置时实际路径为 `/maixapp/modelbest/current/apps/map_omni_cam2/config.example.json`。OTA 后由官方包装器负责为 0644 的二进制加执行权限，不手动改 OTA 文件。

完整记录与证据边界见 [docs/VERIFICATION.md](docs/VERIFICATION.md)。仓库不放伪造真机视频、不放 Pillow 概念图冒充上屏截图、不把 dry-run 冒充硬件结果。当前仍应继续补的是：**录到 o5 真正调用某个自定义工具的一轮，以及接实物舵机后的动作视频。**

## 真机复核清单（后续补证）

1. 板子开机、联网、绑好后，从设置 → 设备信息拿 IP。官方上手文档推荐 Wi‑Fi；USB 备选需要 Windows 正常绑定 NCM 或 RNDIS 之一。本项目这次用板子连电脑热点以 Wi‑Fi 完成真机验证。
2. SSH 能登录后，`bash /root/pineacam/install_tools.sh status` 确认 `/health`；PC 端先跑 `python -m unittest discover -s tests -v`。
3. 退出会占用摄像头/麦克风的程序，启动 O5 Harness，说“把舵机转到 90 度”。看 `tools.log` 出现 `POST /servo {"angle":90}`，模型口播回执；这一步尚未录到，不应在投稿里写成已验证。
4. 实物舵机需要外部合适供电、共地；板端 IO 是 **3.3V**，不要把 5V 灌入信号脚；不要占与 PWM6 冲突的照明控制。接实物后确认角度范围与方向并标定。
5. `/photo` 已在 O5 停止时单独验证成功；它与实时 Harness 共用摄像头是否会冲突尚未验，所以不要把拍照当作已保证可并在实时会话里调用。
6. 录一段一镜到底：板子本体、O5 Harness 会话、口令、工具日志中的 Function Call/HTTP 回执、舵机动作；可用控制台真机渲染图与真机 HTTP 日志作现阶段截图材料。

## 贡献与许可

欢迎在板子上复现后提交日志与修复 PR。MIT License；使用 MaixPy / OpenBMB 模型时同时遵守其各自许可与服务条款。本项目为社区整理，不代表 OpenBMB 或 Sipeed 官方发行。
