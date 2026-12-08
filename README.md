# lan-kvm-share

用一套鼠标键盘，通过局域网控制两台 Windows 电脑。类似 Barrier / Synergy 的轻量实现：纯 Python，只依赖 `pynput`。

> **English summary:** Share one mouse and keyboard across two Windows PCs over LAN. The PC you sit at runs the server; the other PC runs the client. Move the mouse to the screen edge (or press `Ctrl+Alt+S`) to switch control. TCP port 24800, shared-secret auth, LAN only. See “Quick start (Windows)” below.

---

## 它能做什么 / 不能做什么

能做：

- 鼠标移动、左/右/中键点击、滚轮
- 键盘按下 / 松开（包括 Shift、Ctrl、Alt、方向键、F1–F12 等）
- 鼠标移到屏幕边缘自动切换到另一台电脑，`Ctrl+Alt+S` 随时切回来
- 断线后客户端自动重连；切换 / 断线时自动松开所有按键，不会“卡键”

不能做（当前版本的局限，见文末）：

- 不能传文件、不能共享剪贴板、不能传声音
- 两台电脑必须在同一个局域网，不能跨互联网使用
- 只能一对一（一台服务器 + 一台客户端），不支持多台客户端同时连
- 不能控制锁屏 / 登录界面（Windows 登录界面下 `pynput` 不工作）

---

## 快速开始（Windows，两个电脑都要做）

### 1. 准备工作

两台电脑都需要：

- Windows 10 / 11（64 位）
- Python 3.9 或更高：去 [python.org](https://www.python.org/downloads/windows/) 下载安装，**安装时勾选 “Add python.exe to PATH”**
- 在同一个局域网（同一台路由器 / 同一个 Wi-Fi，有线更好）

### 2. 下载项目

```bat
git clone https://github.com/<你的用户名>/lan-kvm-share.git
cd lan-kvm-share
```

或者直接下载 ZIP 解压，进到解压后的文件夹。

### 3. 安装依赖

在**两台电脑**上都执行（命令提示符 CMD 或 PowerShell）：

```bat
py -m pip install -r requirements.txt
```

只装一个包：`pynput`。

### 4. 改配置

```bat
copy config.example.json config.json
notepad config.json
```

至少改这两处，两台电脑的 `config.json` 必须一致：

| 字段 | 改成什么 |
| --- | --- |
| `token` | 一串又长又随机的口令，例如 `9fK2-xQ7z-...`，两台电脑填一样的 |
| `remote_host` | **服务器电脑**在局域网的 IP（见下一步怎么查） |

其它字段可以先不动：`server_port` / `remote_port` 默认 `24800`，`edge` 默认 `right`（从右边缘切过去），`sensitivity` 默认 `1.0`。

**查服务器 IP**：在服务器电脑上按 `Win+R`，输入 `cmd`，运行：

```bat
ipconfig
```

找“无线局域网适配器 WLAN”或“以太网适配器”下面的 `IPv4 地址`，一般是 `192.168.1.x` 或 `192.168.0.x`，填到两台电脑的 `remote_host` 里。

### 5. 放行防火墙（只在服务器电脑上做）

Windows 防火墙默认会拦住 24800 端口。以**管理员身份**打开命令提示符（开始菜单搜 `cmd` → 右键 → 以管理员身份运行），执行：

```bat
netsh advfirewall firewall add rule name="lan-kvm-share" dir=in action=allow protocol=TCP localport=24800
```

只放行这一个 TCP 端口，不用关防火墙。如果以后不用了，删除规则：

```bat
netsh advfirewall firewall delete rule name="lan-kvm-share"
```

> 如果你用的是第三方杀毒 / 防火墙软件，也要在它里面放行 `python.exe` 或 TCP 24800。

### 6. 启动

**服务器电脑（你坐着的那台，鼠标键盘插在这台上）：**

```bat
py main.py server --config config.json
```

看到 `[server] listening on 0.0.0.0:24800` 就是启动成功了。

**客户端电脑（被控制的那台）：**

```bat
py main.py client --config config.json
```

看到 `[client] connected and authenticated` 就是连上了。

也可以不写 `--config config.json`，程序会自动找当前文件夹下的 `config.json`。命令行也能直接覆盖配置，例如：

```bat
py main.py client --remote-host 192.168.1.100 --token 你的口令
```

### 7. 使用

- 正常用服务器电脑，鼠标键盘都归它。
- 把鼠标一直移到屏幕**右边缘**，控制就切到客户端电脑了，键盘也跟着过去。
- 按 `Ctrl+Alt+S` 可以随时切回来（再按一次又切过去）。
- 停止：两边窗口按 `Ctrl+C`。

---

## 配置说明

`config.json` 全部字段：

| 字段 | 默认值 | 说明 |
| --- | --- | --- |
| `server_host` | `0.0.0.0` | 服务器监听地址，`0.0.0.0` 表示所有网卡 |
| `server_port` | `24800` | 服务器监听端口 |
| `remote_host` | `192.168.1.100` | 客户端要连接的服务器局域网 IP |
| `remote_port` | `24800` | 客户端要连接的端口，要和服务器一致 |
| `token` | `change-me-...` | 两台电脑必须相同的口令，务必改掉默认值 |
| `edge` | `right` | 切换边缘：`left` / `right` / `top` / `bottom` |
| `edge_threshold_px` | `3` | 离边缘多少像素算“碰到边缘” |
| `sensitivity` | `1.0` | 鼠标速度倍数，`0.1`–`5.0` |
| `switch_cooldown_seconds` | `0.6` | 切换后 0.6 秒内不再触发边缘切换，防止来回跳 |
| `client_name` | `lan-kvm-client` | 客户端连接时在服务器日志里显示的名字 |

---

## 工作原理

```
PC-A（服务器，你坐着的那台）                PC-B（客户端，被控制的那台）
┌─────────────────────────────┐            ┌─────────────────────────────┐
│ pynput 监听鼠标/键盘         │  TCP 24800 │ pynput 注入鼠标/键盘       │
│ LOCAL: 只看鼠标到没到边缘    │ ────────▶  │ 收到相对移动 dx,dy 就移动   │
│ REMOTE: 抑制本地输入，转发   │  JSON 事件 │ 收到按键就按下/松开         │
│ 相对位移 + 点击 + 滚轮 + 按键 │  口令校验  │ 断线/切换时自动松开所有按键 │
└─────────────────────────────┘            └─────────────────────────────┘
```

- **相对移动**：切到远程后，服务器把鼠标固定在屏幕中央，每次移动量（dx, dy）发给客户端重放。这样两台电脑屏幕尺寸不一样也能正常用。
- **抑制本地输入**：REMOTE 模式下，服务器会用 `suppress=True` 重建监听，键盘和鼠标不会同时在本地生效；切回 LOCAL 时再重建为不抑制的监听。`pynput` 的 `suppress` 只能在创建监听时设定、停掉的监听不能重用，所以切换时会重建监听（有约 50ms 的间隙）。
- **口令校验**：客户端连上后第一条消息必须是 `{"type": "auth", "token": ...}`，口令不对服务器直接断开。口令用 `hmac.compare_digest` 比较，避免时序攻击。

---

## 安全警告：只在局域网用

- **不要把 24800 端口映射到公网、不要在路由器上做端口转发。** 这个工具没有加密，局域网内任何人拿到口令都能控制你的电脑。
- 口令要长、随机，两台电脑之外的任何地方都不要写这个口令。
- 不在可信的局域网（比如公共 Wi-Fi、公司大网）里用的时候就把程序关掉。
- `config.json` 里有你的口令，**不要提交到 GitHub**（已经写进 `.gitignore` 了，只提交 `config.example.json`）。

---

## 权限说明（Windows）

- 普通权限运行即可控制普通窗口。
- 如果要在客户端上控制**管理员权限运行的窗口**（例如管理员 CMD、任务管理器、某些杀毒软件弹窗），需要**以管理员身份运行客户端**：右键命令提示符 → 以管理员身份运行，再执行 `py main.py client`。
- 同理，服务器端如果要从管理员窗口里切出来，最好也以管理员身份运行服务器。
- 本项目不需要安装驱动、不需要改注册表。

---

## 故障排查

| 现象 | 先检查 |
| --- | --- |
| 客户端一直 `cannot connect` | 服务器开了吗？`remote_host` 是不是服务器的局域网 IP？两台电脑在同一个 Wi-Fi / 路由器下吗？服务器防火墙放行 24800 了吗（第 5 步）？ |
| 连上了但 `authentication failed` | 两台电脑 `config.json` 里的 `token` 是不是一模一样（多一个空格都不行） |
| 鼠标移到边缘不切换 | `edge` 是不是你要的那一边？服务器窗口是不是当前焦点？鼠标要一直顶到边缘再停一下 |
| 切过去后鼠标乱跳 / 太快 / 太慢 | 改 `sensitivity`，比如 `0.7` 变慢、`1.5` 变快，两边重启 |
| 按键“卡住”一直按着 | 先按一次 `Ctrl+Alt+S` 切回本地，再切过去；程序在切换和断线时会自动发 `release_all` 松开所有按键 |
| 服务器上打字没反应 | 你是不是已经切到 REMOTE 模式了？REMOTE 模式下键盘是发给客户端的，按 `Ctrl+Alt+S` 切回本地 |
| 客户端鼠标不动 | 客户端窗口是不是被别的程序抢了焦点？客户端按 `Ctrl+C` 重启一次 |

---

## 项目结构

```
lan-kvm-share/
├── main.py                 # 启动入口：py main.py server / client
├── config.example.json     # 配置模板，复制成 config.json 再改
├── requirements.txt        # 依赖：pynput
├── src/
│   └── lan_kvm/
│       ├── __init__.py
│       ├── __main__.py     # python -m lan_kvm server / client
│       ├── cli.py          # 命令行参数解析
│       ├── config.py       # 配置加载与校验
│       ├── protocol.py     # TCP + JSON 消息协议、口令握手
│       ├── keys.py         # 按键编码/解码（char:a / key:shift）
│       ├── screen.py       # 取屏幕尺寸、判断是否到边缘
│       ├── server.py       # 服务器：监听、边缘切换、转发
│       └── client.py       # 客户端：连接、鉴权、注入、断线重连
├── tests/
│   └── test_protocol.py    # 不需要显示器就能跑的测试
├── LICENSE                 # MIT
└── README.md
```

## 测试

不需要显示器、不需要 `pynput` 就能跑核心测试（协议、配置、边缘判断）：

```bat
py -m unittest discover -s tests -v
```

语法检查全部文件：

```bat
py -m py_compile main.py src\lan_kvm\*.py tests\test_protocol.py
```

## 局限与已知问题

- 只能一对一；第二台客户端连上来会顶掉上一台。
- 不支持剪贴板同步、文件拖拽、声音传输。
- 切换瞬间监听重建有约 50ms 间隙，极少数情况下这 50ms 内的按键可能漏发。
- 客户端掉线期间的输入会丢弃，不会缓存重放。
- 如果两台电脑的键盘布局不同（例如一台中文美式键盘、一台日文键盘），个别符号键可能对不上。
- 不支持锁屏 / 登录界面；只在登录进桌面后工作。

## License

MIT，见 [LICENSE](LICENSE)。
