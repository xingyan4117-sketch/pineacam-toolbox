# 实测记录与证据边界

日期：2026-12-29（CST）。对象：借用的一台松果 CAM（MaixCAM2，`maixcam2-2026-11-20-maixpy-v4.12.6`）。连接方式：板子连电脑热点，Wi‑Fi SSH 到板子；不记录个人凭证和网络口令。

## 1. 板端更新与配置

- 初始 `boot.py status`：`modelbest-suite current=1.0.6`。旧 release 只有 Python 示例，没有 O5 Harness 二进制；`/maixapp/modelbest/current` 实际是指向 `releases/1.0.6` 的符号链接。
- `boot.py check` 返回官方 `stable` 版 `1.1.14`（5,172,322 字节，发布于 2026-12-22）。
- 执行官方 `boot.py apply` 后重启，`status` 显示 `current=1.1.14, previous=1.0.6`；目录出现 `o5-harness-rs`、`config.example.json`、`o5-hwref-capture` 等。官方 `main.py` 包装器在运行时为 OTA 文件补执行权限，并写入 busy；没有手改 OTA 管理目录。
- 由 `/root/pineacam/merge_o5_config.py` 从官方 `config.example.json` 生成 `/root/o5_config.json`：foreground `mode=omni, protocolVersion=5, omniMode=video` 保留；新增 `set_servo`、`take_photo`、`get_board_status` 共 3 个 HTTP 工具。没有发布或记录配置文件中的任何凭证。

## 2. HTTP 工具真机实测

服务 `/root/pineacam/bin/tools_server.py` 由 `pineacam-tools.service` 托管，仅监听 `127.0.0.1:8000`。向板内回环发送真实请求的结果：

| 请求 | 结果 |
|---|---|
| `GET /health` | HTTP 200，JSON `ok=true`，带 Unix 时间戳 |
| `POST /servo {"angle":90}` | HTTP 200，`已把舵机转到 90 度` |
| `POST /servo {"angle":30}` | HTTP 200，`已把舵机转到 30 度` |
| `POST /servo {"angle":45}` | HTTP 200，`已把舵机转到 45 度` |
| `POST /servo {"angle":180}` | HTTP 200，`已把舵机转到 180 度` |
| `POST /photo {"tag":"toolbox-realfirst"}` | HTTP 200，返回 `/root/pineacam/shots/20261229-223526-toolbox-realfirs.jpg`；板上文件 17,583 字节。调用时 O5 headless 已停止，没有其他摄像头占用 |
| `POST /sysinfo {}` | HTTP 200，真实板端 JSON。样本：`{"uptime_s": 5542, "mem_available_mb": 296, "soc_temp_c": 31.4, "load": [5.246..., 4.603..., 3.414...]}`；后续读数为 30.4°C／约 290MB 等动态值 |

**边界**：`/servo` HTTP 200 说明 MaixPy 引脚复用与 PWM 构造/下发路径在真机执行成功，输出对应 90°→7.50%、30°→4.17%、45°→5.00%、180°→12.50% 占空比。这次测试现场没有接实物舵机，因此没有把“HTTP 回执成功”外推为“肉眼看到舵机摆到角度”。`/photo` 仅在 O5 停止时验证成功；与 Harness 实时占用摄像头同时调用尚未验证。

## 3. O5 Harness 真机情况

用官方 `main.py --headless` 在板端启动（有真实共享 binding，不读取或公开其内容）：

- 日志：`o5.main: headless 模式启动，媒体模式: omni`；
- `o5.session: WebSocket 已连接` → `等待排队/会话` → `排队完成，发送 session.init` → `会话就绪`；
- `o5.audio_io: 麦克风已启动（16k 单声道）`，`hwref: confirmed full duplex`；
- 实时模型对现场声音完成了一轮口播应答（日志出现 `[口播回合]`），说明设备绑定与实时语音链路真实可用。
- **没有观察到自定义工具调用**：对着板子请求舵机指令的测试窗口里，模型只应答了环境中的其他语音；`tools.log` 未出现新的 POST /servo 来源。工具服务本身被直接 HTTP 调用成功，不能替代“模型生成 Function Call”的证据。此项标为待复现。
- 验证结束后向 headless 包装进程发 SIGTERM，busy 自动回收，O5 相关进程退出；恢复了 `launcher.service`。未留下常驻 O5 会话。

## 4. 板载界面 Toolbox Console

- 文件：`app/toolbox_console/{app.yaml,main.py,icon.png}`，部署到 `/maixapp/apps/toolbox_console/`。
- `gen_app_info.py` 注册并把 `toolbox_console` 移到首页 basic 之后；`launcher.service` active。
- **真实 MaixPy 渲染证据**：[docs/console.png](console.png)，640×480 RGB，由板上 `python3 main.py --shot ...` 生成并取回。它显示 `AGENT TOOLS ONLINE`、SoC 30.4°C、可用内存 290MB、运行时长 1h37m、1分钟负载 2.41、三类工具卡片与最近调用 `/sysinfo`。不是 Pillow 生成的概念图。
- **GUI 循环证据**：临时停止 launcher 后，板上 `timeout 4 python3 main.py` 持续运行直到超时返回 124、日志无异常；同一时间窗 `tools.log` 记录每秒一次 `/sysinfo`（22:42:52、53、54、55），真实反映界面自动刷新；随后重新启动 launcher，两个服务 active。未留下常驻测试 GUI 进程。
- 发现并修复界面右对齐裁切：板上 `image.string_size(text, font=F_SMALL)` 的实测宽度与字符估算不同，改用它测宽后重新渲染，顶部英文标与右侧模型标签完整显示。

## 5. 电脑端回归（可复现）

在仓库根目录运行：

```bash
python -m unittest discover -s tests -v
```

结果：9 项通过。覆盖 HTTP dry-run（health、90° 回执、0/180 限幅、sysinfo 无假值、404、400、/exec 默认关闭）与配置合并（首次复制、幂等、同名覆盖、备份）。

模拟硬件限制不是因为能力缺失，而是为了把证据分层：电脑能证明协议与确定性逻辑，不能替代松果 CAM 上屏、麦克风收音、摄像头或舵机实物。

## 6. 投稿时可如实表述的范围

- 可以写“真机可运行的板载控制台与应用原型，已在松果 CAM 上显示界面并实时读取真板状态”。
- 可以写“自定义 HTTP 工具服务在真机运行，舵机 PWM、拍照、状态查询接口实测返回成功”。
- 可以写“O5 Harness 在该真机完成绑定、实时会话 Ready 与语音应答”。
- 不要写“已录到 o5 自动调用舵机工具”或“实物舵机已随语音转动”；这两项尚无本次实测证据。待补验后更新本文件、README 与投稿表单，不静默升级证据等级。
