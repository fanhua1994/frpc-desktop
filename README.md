# FRPC 桌面客户端

一个基于 Python 和 Tkinter 开发的 FRPC 图形化桌面客户端，提供友好的用户界面来管理和配置 FRPC 服务。

## 功能特性

### 🎯 核心功能

- **服务管理**
  - 一键启动/停止 FRPC 服务
  - 实时显示服务运行状态
  - 自动检测服务状态
  - 启动后自动检测 GitHub 新版本，发现新版本后台自动下载，下载完成后可一键更新并重启

  ![服务状态](images/status.png)

- **局域网远程管理（新增）**
  - 除了本机运行，还支持通过「IP + 端口 + 凭证（可选）」连接内网其他设备上运行的 frpc 管理面板
  - 连接后可远程查看服务状态、管理代理规则（新增 / 编辑 / 删除 / 启停）并热重载远端配置
  - 写回远端配置时仅替换代理规则，保留远端原有的服务器、认证、传输等配置项
  - 两种运行模式互不影响，可随时在设置中切换

  ![局域网远程管理](images/remote.png)

- **配置管理**
  - 图形化配置界面
  - 支持服务器地址、端口、Token 等基础配置
  - 支持 Web 服务地址和端口配置
  - 支持日志级别配置
  - 自动保存配置到 `configs/frpc.toml`

  ![配置设置](images/setting.png)

- **代理管理**
  - 可视化代理列表
  - 支持新增、编辑代理配置
  - 支持启用/禁用开关：关闭后停止穿透，配置数据保留
  - 支持多种代理类型：TCP、UDP、HTTP、HTTPS、TCPMux、STCP、SUDP、XTCP
  - 根据代理类型动态显示配置字段
  - 实时同步代理状态

  ![代理配置](images/proxy.png)

- **日志查看**
  - 实时日志显示
  - 自动刷新（每2秒）
  - 自动滚动到底部
  - 支持手动刷新和清空日志

  ![运行日志](images/log.png)

- **数据验证**
  - IP 地址格式验证
  - 端口范围验证（1-65535）
  - 服务器端口范围限制
  - 防止非法输入

## 系统要求

- Python 3.7 或更高版本
- Windows 操作系统（推荐）
- FRPC 可执行文件（`frpc.exe`）

## 安装说明

### 1. 克隆或下载项目

```bash
git clone <repository-url>
cd frpc-desktop
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 准备 FRPC 可执行文件

确保您有 FRPC 的可执行文件（`frpc.exe`），可以从 [FRP 官方仓库](https://github.com/fatedier/frp) 下载。

### 4. 打包 exe

发布包命名规则：`frp-desktop-{版本号}.exe`（版本号来自 `app/version.py`），并嵌入 `logo.ico`。

推荐使用发布脚本：

```bash
python build_release.py
```

脚本会在打包前写入 `release_info.json`（版本号与发布时间），并随 exe 一并打包。打开应用后，「服务」页顶部和左侧栏底部会显示版本号和发布时间。

也可手动执行（请同步修改版本号，并自行生成/携带 `release_info.json`）：

```bash
pyinstaller --onefile --windowed --icon=logo.ico --name frp-desktop-1.0.4 --add-data "logo.ico;." --add-data "release_info.json;." main.py
```

打包结果位于 `dist/frp-desktop-1.0.4.exe`。

## 使用方法

### 启动应用

```bash
python main.py
```

### 首次使用

1. **初始化配置**
   - 首次启动时，如果检测到 `configs/frpc.toml` 不存在，会自动弹出配置窗口
   - 填写服务器 IP、端口、Token（可选）等信息
   - 配置 FRPC.exe 路径
   - 设置服务器端口范围（用于限制代理的远程端口）
   - 点击"保存"完成配置

2. **启动服务**
   - 在"服务"页面点击"启动"按钮
   - 服务启动后，状态会显示为"运行中"
   - 此时"代理"菜单会变为可用状态

3. **管理代理**
   - 点击"代理"菜单进入代理管理页面
   - 点击"新增"按钮添加新代理
   - 双击列表中的代理可以编辑
   - 支持多种代理类型，根据类型自动显示相应配置字段

4. **查看日志**
   - 点击"日志"菜单查看运行日志
   - 日志会自动刷新
   - 可以手动点击"刷新"或"清空"按钮

5. **修改设置**
   - 点击"设置"菜单可以重新配置基础设置
   - 修改设置不会影响已有的代理配置

### 局域网远程管理

除本机运行外，客户端还可以连接内网中其他设备上运行的 frpc 管理面板，远程管理该实例。

1. **被管理的设备（运行 frpc 的一端）**
   - 在「设置 → 服务器 → 管理面板」中把监听地址设为 `0.0.0.0`（或本机内网 IP），设置监听端口，按需填写访问用户名与密码
   - 也可以在「设置 → 连接方式 → 本机运行」中点击「监听地址设为 0.0.0.0（允许内网连接）」快速修改
   - 在系统防火墙中放行该管理端口；对应的 `frpc.toml` 片段如下：

     ```toml
     webServer.addr = "0.0.0.0"
     webServer.port = 7400
     # 可选：同时填写才启用认证
     webServer.user = "admin"
     webServer.password = "******"
     ```

2. **发起管理的设备（本客户端）**
   - 打开「设置 → 连接方式」，运行模式选择「局域网管理」
   - 填写目标地址（IP 或主机名）、管理端口，以及可选的访问用户名与密码
   - 点击「测试连接」确认可达且认证通过后保存
   - 回到「服务总览」点击「连接远程」，连接成功后即可进入「代理管理」管理远程实例的代理规则；点击「断开连接」仅结束管理连接，不会停止远程 frpc

3. **说明**
   - 远程模式无需在本机安装或运行 `frpc.exe`，也不会修改本地 `configs/frpc.toml`
   - 代理的新增、编辑、删除与启停会直接写回远程配置并热重载，远端其余配置（服务器地址、Token、transport 等）保持不变
   - 远程设备的运行日志保存在其本地磁盘，无法通过管理接口读取；远程模式下「运行日志」页会给出提示
   - 代理编辑弹窗中的远程端口范围、是否启用子域名等客户端偏好仍取自本机设置

## 配置说明

### 基础配置

配置文件：`configs/frpc.toml`

```toml
serverAddr = "服务器地址"
serverPort = 7000

# 认证配置
auth.method = "token"
auth.token = "访问令牌（可选）"

# 监控
webServer.addr = "127.0.0.1"
webServer.port = 7400

# 日志配置
log.to = "logs/frpc.log"
log.level = "info"  # trace, debug, info, warn, error
```

### 代理配置示例

```toml
[[proxies]]
name = "代理名称"
type = "tcp"  # tcp, udp, http, https, tcpmux, stcp, sudp, xtcp
enabled = true
localIP = "127.0.0.1"
localPort = 8080
remotePort = 6000  # TCP/UDP 类型需要
# subdomain = "子域名"  # HTTP/HTTPS/TCPMux 类型需要
# customDomains = ["域名1", "域名2"]  # HTTP/HTTPS/TCPMux 类型需要
```

### 应用配置

配置文件：`configs/frpc_config.json`

```json
{
  "frpc_exe_path": "E:/frp_0.66.0_windows_amd64/frpc.exe",
  "port_range_min": 1,
  "port_range_max": 65535,
  "manage_mode": "local",
  "remote_host": "192.168.1.100",
  "remote_port": 7400,
  "remote_user": "",
  "remote_password": ""
}
```

- `manage_mode`：`local` 为本机运行 frpc（默认），`remote` 为连接局域网内其他设备的 frpc 管理面板
- `remote_*`：远程管理目标与可选凭证，仅在 `remote` 模式下生效；切回 `local` 时会保留这些字段
- 远程模式下管理实时生效，不需要本地 `configs/frpc.toml`

## 项目结构

```
frpc-desktop/
├── main.py              # 程序入口
├── app/                 # 应用模块
│   ├── service.py       # 主窗口和服务管理
│   ├── setting.py       # 配置管理界面
│   ├── proxy.py         # 代理管理界面
│   ├── config_api.py    # 配置文件读写和 API 交互
│   ├── log.py           # 日志查看
│   ├── updater.py       # GitHub 版本检测与自动更新（下载、校验、替换重启）
│   ├── theme.py         # 主题配色、字体与全局 ttk 样式
│   ├── widgets.py       # 自绘控件库（圆角卡片、渐变按钮、开关、图标等）
│   └── util.py          # 工具函数（校验、窗口居中）
├── requirements.txt     # Python 依赖
├── images/              # 应用截图
├── configs/             # 配置目录（运行时生成）
│   ├── frpc.toml        # FRPC 配置文件
│   └── frpc_config.json # 应用配置文件
├── logs/                # 日志目录（运行时生成）
│   └── frpc.log         # 日志文件
└── README.md            # 项目说明文档
```

## 功能模块说明

### main.py
程序入口，负责初始化配置和启动主窗口。

### service.py
- `MainWindow` 类：主窗口管理
- 本机服务启动/停止，或远程实例的连接/断开与状态监听
- 日志查看和管理
- 菜单导航

### setting.py
- 配置界面显示（连接方式 / 服务器 / 客户端）
- 配置文件的读取和生成
- 按运行模式加载配置（本机读 `frpc.toml`，远程通过管理接口读取）
- IP 和端口验证
- 端口范围管理

### proxy.py
- `ProxyManager` 类：代理管理
- 代理列表显示
- 代理新增/编辑对话框
- 代理配置验证

### config_api.py
- FRPC Web API 交互（`/api/status`、`/api/config`、`/api/reload`）
- 按管理方式解析 baseUrl 与认证，提供远程连接测试
- 远程配置读取与写回（仅替换 proxies，保留未知字段的 TOML 序列化）
- 配置读写与热重载
- 代理状态查询

### log.py
- 运行日志查看
- 自动刷新与清空

### updater.py
- 通过 GitHub Releases API（附带 Atom 兜底）检测 `fanhua1994/frpc-desktop` 最新版本
- 有新版本时后台自动下载到 `%LOCALAPPDATA%\frpc-desktop\updates`，并校验文件大小、SHA256 与 PE 头
- 打包后的 exe 支持一键更新：生成批处理脚本等待当前进程退出后替换 exe 并重新启动
- 开发模式（`python main.py`）只检测与下载，不执行自我替换，可点击「查看发布页」

### util.py
- IP/域名/端口格式校验
- 窗口居中显示

## 注意事项

1. **服务启动前**
   - 确保已正确配置 `configs/frpc.toml`
   - 确保已设置 `frpc.exe` 路径
   - 确保服务器地址和端口正确

2. **代理配置**
   - TCP/UDP 类型必须填写 `remotePort`
   - HTTP/HTTPS/TCPMux 类型必须填写 `subdomain` 或 `customDomains`（至少一个）
   - `remotePort` 必须在设置的端口范围内
   - `localPort` 必须在 1-65535 之间

3. **日志文件**
   - 日志文件默认保存在程序运行目录下的 `logs/frpc.log`
   - 清空日志会永久删除日志内容，请谨慎操作

4. **服务状态**
   - 服务未启动时，"代理"菜单不可用
   - 停止服务时，如果当前在代理页面，会自动切换回服务页面

5. **局域网远程管理**
   - 目标设备的 frpc 管理面板必须监听内网可达的地址（如 `0.0.0.0`），并放行防火墙端口
   - 远程管理会直接改写目标设备的 `frpc.toml` 并热重载；请确保凭证正确，避免误操作他人实例
   - 远程模式下日志页不读取本地日志，请在目标设备上查看

## 常见问题

### Q: 启动服务失败？
A: 请检查：
- `configs/frpc.toml` 文件是否存在且配置正确
- `frpc.exe` 路径是否正确
- 服务器地址和端口是否可访问

### Q: 代理无法添加？
A: 请检查：
- 服务是否已启动
- 代理名称是否重复
- 必填字段是否都已填写
- 端口是否在有效范围内

### Q: 日志不显示？
A: 请检查：
- 服务是否已启动
- `logs/frpc.log` 文件是否存在
- 日志级别配置是否正确

## 开发说明

### 技术栈
- Python 3.7+
- Tkinter（GUI 框架）
- Pillow（自绘圆角卡片、渐变按钮与矢量图标）
- Requests（HTTP 请求）
- tomllib / tomli（TOML 配置解析）

### 代码规范
- 遵循 PEP 8 代码规范
- 使用中文注释和文档字符串
- 模块化设计，职责分离

## 许可证

本项目采用 MIT 许可证。

## 贡献

欢迎提交 Issue 和 Pull Request！

## 更新日志

### v1.0.4
- 全新视觉体系：深色渐变侧栏 + 轻色内容区，统一圆角卡片与靛蓝主题色
- 服务页升级为「服务总览」：运行状态主卡、连接概览、版本信息与快捷操作
- 代理页改为自定义代理列表：类型徽章、状态胶囊、行内开关与操作按钮，并支持空状态引导
- 日志页新增级别筛选（全部 / 信息 / 警告 / 错误）、自动滚动开关与日志语法着色
- 设置窗口改为双栏卡片布局，访问令牌与密码支持显示/隐藏切换；新增「连接方式」页
- 代理编辑弹窗改为类型卡片选择 + 动态字段；成功操作改用右下角轻量 Toast 提示
- 界面绘制新增 Pillow 依赖（已加入 `requirements.txt`），用于抗锯齿圆角、渐变与图标
- 新增 GitHub 版本检测与自动更新：启动后自动检查新版本并后台下载，下载完成后可一键替换重启；版本卡片实时显示检查/下载进度与状态
- 新增「局域网远程管理」：通过 IP / 主机名、管理端口与可选用户名密码连接内网其他设备的 FRPC 管理面板，支持测试连接
- 远程模式下服务总览显示远程连接状态，可连接 / 断开远程实例；代理管理直接读写远端配置并热重载，保留远端其余配置项
- 远程模式下「运行日志」页提示日志位于远程设备本地；设置菜单随时可打开以调整连接目标
- 管理接口请求忽略系统环境变量中的 HTTP(S) 代理，避免内网地址被代理转发
- 修复鼠标滑过代理列表时行高亮抖动、相邻两行同时高亮以及行间分割线上下闪动的问题

### v1.0.3
- 代理支持启用/禁用开关：关闭后停止穿透，配置数据保留
- 代理列表以配置为准展示，禁用项仍可见；支持工具栏与右键快速切换
- 修复代理列表表头与数据列不对齐
- 启用代理后自动轮询刷新，避免短暂显示 `wait start`
- 每 30 秒监听 frpc 进程，存在/退出时及时刷新服务状态与菜单
- 启动/停止服务超过 10 秒未完成则提示失败并恢复 UI

### v1.0.2
- 配置文件改为保存在 `configs/`：`frpc.toml`、`frpc_config.json`
- 日志文件改为保存在 `logs/frpc.log`，启动时自动创建目录
- 兼容旧版：自动将根目录配置与 `frpc.log` 迁移到新目录

### v1.0.1
- 美化客户端界面：侧边栏导航、卡片式布局与统一主题
- 设置页支持从 GitHub Releases 选择版本并下载官方 frpc
- 修复中文环境下复选框显示为 `x` 的问题
- 窗口应用 `logo.ico` 图标
- 服务页与侧栏显示版本号和发布时间
- 新增 `build_release.py`，按 `frp-desktop-{版本号}.exe` 规则打包
- README 对应功能处加入应用截图
- 忽略构建产物、本地配置与 `release_info.json`

### v1.0.0
- 初始版本发布
- 支持基础配置管理
- 支持服务启动/停止
- 支持代理管理
- 支持日志查看

---

**注意**：本项目仅提供图形化界面，需要配合 FRP 官方客户端使用。FRP 项目地址：https://github.com/fatedier/frp
