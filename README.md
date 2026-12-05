<div align="center">

<img src="docs/assets/logo.svg" width="112" alt="WorkOut">

# WorkOut

**准时下班提醒 · 12 套主题皮肤与天气换装 · 双机键鼠共享与边缘拖传文件**

[English](README_EN.md) · [官网 / Landing Page](https://383486041.github.io/workOut/) · [下载](https://github.com/383486041/workOut/releases) · [报告问题](https://github.com/383486041/workOut/issues)

[![License: MIT](https://img.shields.io/badge/License-MIT-5B8CFF?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.9%2B-22D3EE?style=flat-square)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-34D399?style=flat-square)]()
[![Skins](https://img.shields.io/badge/Skins-12%20themes-F59E0B?style=flat-square)](#-12-套皮肤与天气换装)
[![Dependencies](https://img.shields.io/badge/deps-PyQt6%20only-5B8CFF?style=flat-square)](requirements.txt)
[![Stars](https://img.shields.io/github/stars/383486041/workOut?style=flat-square&color=FBBF24)](https://github.com/383486041/workOut/stargazers)

</div>

---

**WorkOut** 是一款轻量级 **Windows 桌面效率与健康小工具**，把上班族每天最常用的四件事装进一个应用：

- ⏰ **准时下班** —— 到点全屏庆祝提醒 + 桌面透明挂件倒计时
- 🖱 **跨屏协作** —— 一套键鼠控制两台电脑，文件拖到屏幕边缘即传
- 💧 **健康守护** —— 久坐起身、喝水提醒与身体水分评估
- 🎨 **12 套皮肤** —— 全屏提醒、挂件、设置中心与健康卡片一键换肤

> 除 `PyQt6` 外无任何第三方运行时依赖：跨屏输入注入、低级钩子与 OLE 拖放全部通过 `ctypes` 直接调用 Win32 API，**无需驱动、无需运行库、零遥测**。

## 📖 目录

| 功能与体验 | 上手与细节 |
| --- | --- |
| [✨ 核心能力](#-核心能力) | [🚀 快速开始](#-快速开始) |
| [🎨 12 套皮肤与天气换装](#-12-套皮肤与天气换装) | [📊 性能基准](#-性能基准) |
| [⏰ 下班提醒与桌面挂件](#-下班提醒与桌面挂件) | [🏗 架构与项目结构](#-架构与项目结构) |
| [🖱 跨屏协作](#-跨屏协作workout-link) | [🧪 开发与测试](#-开发与测试) |
| [💧 健康守护](#-健康守护) | [❓ 常见问题](#-常见问题) |

---

## ✨ 核心能力

| | |
| --- | --- |
| ⏰ **准时下班**<br>多个提醒时间点、全屏庆祝提醒、工时进度环、桌面挂件倒计时 | 🖱 **跨屏协作**<br>一套键鼠接管两台电脑，剪贴板双向同步，拖文件到边缘即传 |
| 💧 **健康守护**<br>久坐与喝水提醒，基于体重 / 气温 / 活动量的身体水分评估 | 🎨 **12 套皮肤**<br>玻璃拟态、漫画、像素、东方 Project、治愈场景，附天气换装 |

### 🖼 预览

<table>
<tr>
<td width="50%"><img src="docs/assets/demo.gif" alt="全屏下班提醒"></td>
<td width="50%"><img src="docs/assets/settings-dashboard.png" alt="设置中心"></td>
</tr>
<tr>
<td align="center">到点全屏提醒（多主题与动效）</td>
<td align="center">设置中心（所有更改即时生效）</td>
</tr>
</table>

---

## 🎨 12 套皮肤与天气换装

皮肤会一键同步作用于**全屏提醒、桌面挂件（完整立绘 & 紧凑胶囊）、设置中心与健康提醒卡片**。每套皮肤均配有定制全屏背景插画、透明抠图挂件，以及**雨天 / 寒冷 / 酷暑独立换装**；默认皮肤额外提供 8 套随时间与天气自动切换的 2D 猫咪立绘。

| 皮肤 | Key | 分类 | 视觉风格与挂件 |
| --- | --- | --- | --- |
| **玻璃拟态**（默认） | `glass` | 默认 | 深色毛玻璃、极光 / 星尘 / 星河 / 水墨动效、8 套 2D 贴纸橘猫 |
| **美漫风** | `comic` | 漫画 / 像素 | 黄蓝撞色美漫分镜、粗黑墨线与硬投影、披风橘猫 |
| **黑白日漫** | `manga` | 漫画 / 像素 | 纯黑白少年漫集中线与网点纸、G 笔日漫猫 |
| **波普糖果** | `pop` | 漫画 / 像素 | 原宿波普糖果插画、深紫墨线、爱心墨镜糖果猫 |
| **像素风** | `pixel` | 漫画 / 像素 | 16-bit 复古日落城市、零圆角 RPG 对话框、蓝巾像素猫 |
| **博丽灵梦** | `reimu` | 东方 Project | 博丽神社廊下品茶插画、和纸暖白卡片与绯红点缀、Q 版灵梦 |
| **雾雨魔理沙** | `marisa` | 东方 Project | 静谧月夜扫帚插画、护眼暗色星金卡片、Q 版魔理沙 |
| **灵梦 & 魔理沙** | `reimari` | 东方 Project | 神社廊下双人茶歇插画、柔雾暖白卡片、Q 版双人挂件 |
| **蕾米莉亚** | `remilia` | 东方 Project | 红魔馆满月阳台插画、暗绒绯红护眼卡片、Q 版蕾米 |
| **十六夜咲夜** | `sakuya` | 东方 Project | 红魔馆午后怀表插画、银灰藏蓝卡片、Q 版咲夜 |
| **深夜咖啡馆** | `lofi` | 氛围治愈 | 雨夜暖灯与眠猫插画、焦糖深咖护眼卡片、咖啡师橘猫 |
| **夏日云野** | `ghibli` | 氛围治愈 | 夏日草坡公交站插画、鼠尾草绿卡片、草帽猫 |

<div align="center">
<img src="docs/assets/skins-popups.png" width="860" alt="12 套皮肤全屏提醒总览">
</div>

**桌面挂件（完整立绘 / 紧凑胶囊）**

<div align="center">
<img src="docs/assets/skins-widgets-grid.png" width="860" alt="12 套皮肤桌面挂件总览">
<br>
<img src="docs/assets/widgets-compact.png" width="860" alt="12 套皮肤紧凑胶囊模式">
</div>

<details>
<summary><b>展开查看 12 套皮肤 × 8 种时间 / 天气状态完整长图（96 态）</b></summary>
<br>
<div align="center">
<img src="docs/assets/skins-showcase-long.png" width="860" alt="12 套皮肤 × 8 状态完整长图">
</div>
</details>

> **自定义换装**：在 `app/resources/skins/` 放置 `pet_<皮肤key>_<状态>.png` 即可覆盖对应立绘，状态支持
> `morning` / `noon` / `afternoon` / `evening` / `night` / `rain` / `cold` / `hot`。

---

## ⏰ 下班提醒与桌面挂件

| 能力 | 说明 |
| --- | --- |
| **多时间点 + 工作日** | 如 17:55 收拾工位、18:00 打卡；周一至周日任意组合 |
| **全屏提醒** | 实时时钟、今日工时进度环与彩带；默认皮肤支持 9 套配色与 5 种动效 |
| **2D 桌面挂件** | 8 款 2D 贴纸橘猫随时间和天气自动切换；支持拖拽记忆、置顶、锁定、缩放与紧凑胶囊模式 |
| **贪睡与快捷键** | 「再忙 5 分钟」、自动关闭倒计时、`Esc` / `Enter` / `S` 快捷键 |
| **休眠补提醒** | 系统休眠错过整分后，2 分钟内自动补发提醒 |

<div align="center">
<img src="docs/assets/widget-morning.png" width="180" alt="晨间咖啡">
<img src="docs/assets/widget-afternoon.png" width="180" alt="午后期待">
<img src="docs/assets/widget-rain.png" width="180" alt="雨天">
<img src="docs/assets/widget-cold.png" width="180" alt="寒冷">
</div>

---

## 🖱 跨屏协作（WorkOut Link）

| 能力 | 说明 |
| --- | --- |
| **共享鼠标与键盘** | 光标顶到屏幕边缘即可跨到另一台电脑，键盘同步跟随；被控端按 `Esc` 立即夺回控制权 |
| **边缘拖传文件** | 拖拽文件顶到屏幕边缘，传送门亮起后松手即传；256 KB 分片 + 流式 SHA-256 校验 + 目录自动打包 |
| **剪贴板同步** | 文本双向同步；支持一端复制文件、另一端直接粘贴 |
| **局域网自动发现** | 主控端 UDP 广播发现，从机一键连接，支持可选 PIN 配对码 |

<div align="center">
<img src="docs/assets/link-portal.png" width="86" alt="边缘传送门">
<img src="docs/assets/settings-link-transfer.png" width="720" alt="传输列表">
</div>

---

## 💧 健康守护

| 能力 | 说明 |
| --- | --- |
| **久坐提醒** | 连续久坐到点提醒起身（5–120 分钟可调）；3 分钟无键鼠输入自动判定已起身，每次附随机拉伸建议 |
| **喝水提醒** | 间隔提醒（10–180 分钟），今日达标后自动免打扰；一键记录 `+150 / +250 / +500 ml` |
| **身体水分评估** | 每日需水量 = 体重 × 35 ml + 活动量 + 高温加成，按清醒时段估算缺水比例并给出 5 级状态与四维评分 |
| **本地可视化** | 流动水面人形剪影、24 小时饮水时间轴、近 30 天趋势线，数据仅保存在本机 `health.json` |

<div align="center">
<img src="docs/assets/settings-health.png" width="720" alt="身体状态">
<br>
<img src="docs/assets/health-sit-card.png" width="440" alt="久坐提醒">
<img src="docs/assets/health-water-card.png" width="440" alt="喝水提醒">
</div>

> 水分模型为科普级估算，**不构成医疗建议**；如伴随头晕等不适请及时就医。

### 🧩 工程细节

- **开机自启**（注册表，免管理员权限）、**单实例守护**、**中英双语界面**
- **配置自动迁移**：旧版扁平配置自动升级为嵌套结构并原子写入
- **绘制安全网**：所有自绘组件统一包裹异常保护，绘制异常不会导致程序崩溃
- **后台零负担**：调度器每秒仅执行少量整数比较；动效仅在窗口可见时运行

---

## 🚀 快速开始

**系统要求**：Windows 10 / 11；源码运行需 Python 3.9+。

### 方式一：下载 EXE（推荐）

前往 [Releases](https://github.com/383486041/workOut/releases) 下载 `WorkOut.exe`，双击即可运行（无需安装 Python）。

### 方式二：源码运行

```bash
git clone https://github.com/383486041/workOut.git
cd workOut
pip install -r requirements.txt

python main.py             # 正常启动
python main.py --preview   # 启动后立即预览全屏提醒
python main.py --minimized # 最小化到托盘启动
```

### 30 秒开启跨屏协作

1. **主控端**：设置 → 跨屏协作 → 启用 → 角色选「主控」，记下局域网地址。
2. **从机**：同样启用 → 角色选「从机」→ 在「局域网设备」里点击主控的 **连接**。
3. 把鼠标推向屏幕边缘即可跨屏；拖拽文件到边缘、看到传送门亮起后松手即可传输。

> ⚠️ 若另一台电脑前台是**管理员权限**窗口，Windows UIPI 会阻止输入注入，请将 WorkOut 也以管理员身份运行。

---

## 📊 性能基准

以下数据来自 `pytest tests/test_stress.py -s`（单机回环，Python 3.13 / Windows）：

| 场景 | 实测指标 |
| --- | --- |
| JSON 控制帧编解码 | **428,000 帧/秒**（42.9 MB/s） |
| 鼠标二进制帧 | **1,700,000 帧/秒** |
| 边缘检测 | **1,175,000 次/秒** |
| 4 MB 单帧吞吐 | **269 MB/s** |
| 64 MB 文件传输（含 SHA-256 校验） | **129 MB/s** |
| 40 个小文件并发传输 | **0.1 秒**（内存增长仅 771 KB，无泄漏） |
| 鼠标事件转发 | **373,000 事件/秒**，对端仅接收合并后的最终位置 |
| 三年分钟级调度模拟 | **782 次触发，与预期完全一致** |

---

## 🆚 与同类工具对比

| 特性 | WorkOut | Input Leap / Barrier | Mouse without Borders |
| --- | :---: | :---: | :---: |
| 共享鼠标键盘 + 剪贴板同步 | ✅ | ✅ | ✅ |
| **拖文件到边缘即传输** | ✅ | ❌ | ✅ |
| 局域网自动发现 + 配对码 | ✅ | ❌ | 部分支持 |
| 准时下班提醒 + 12 套皮肤 + 桌面挂件 | ✅ | ❌ | ❌ |
| 久坐 / 喝水健康提醒 | ✅ | ❌ | ❌ |
| 无需安装驱动 | ✅ | ✅ | ✅ |
| 运行依赖 | 仅 PyQt6 | C++ 需编译 | .NET |
| 开源协议 | MIT | GPL | 闭源 |

---

## 🏗 架构与项目结构

```mermaid
flowchart LR
    subgraph 本机
        H[低级鼠标/键盘钩子] --> S[会话状态机<br/>LOCAL / FORWARD / INJECT]
        S -->|绝对坐标帧| T[TCP 传输<br/>读写线程 + 心跳 + 帧合并]
        S --> I[SendInput 注入]
        D[OLE 拖放目标<br/>边缘传送门] --> F[文件传输<br/>分片 + 确认 + SHA-256]
        C[剪贴板轮询] --> S
        F --> T
    end
    subgraph 对端
        T <-->|TCP 24800| T2[对端传输层]
        T2 --> S2[对端会话]
        S2 --> I2[SendInput 注入]
    end
    U[UDP 广播发现<br/>24801] -.-> T2
```

📖 详细协议与架构说明见 [docs/architecture.md](docs/architecture.md) 与 [docs/protocol.md](docs/protocol.md)。

```text
workOut/
├── main.py                    # 入口：单实例守护、组件装配、信号编排
├── app/
│   ├── config.py              # 配置中心（嵌套结构 / 自动迁移 / 原子写入）
│   ├── scheduler.py           # 下班调度引擎
│   ├── health.py              # 健康与身体水分计算模型
│   ├── health_service.py      # 健康提醒调度与离开检测
│   ├── weather.py             # 实时天气服务与离线缓存
│   ├── autostart.py           # 开机自启（注册表）
│   ├── single_instance.py     # 命名管道单实例守护
│   ├── i18n.py                # 中英双语
│   ├── resources/
│   │   ├── pets/              # 默认 8 款 2D 贴纸猫咪立绘
│   │   ├── skins/             # 11 套插画背景 + 各皮肤换装立绘（玻璃拟态使用动态背景）
│   │   └── icons/             # 应用图标
│   ├── link/                  # 跨屏协作（协议 / 传输 / 发现 / 钩子 / 注入 / 文件拖传）
│   └── ui/                    # 界面层
│       ├── skins.py           # 12 套皮肤定义、QSS 生成与漫画组件
│       ├── assets.py          # 插画资源与按状态换图加载器
│       ├── effects.py         # 全屏背景动效与彩带
│       ├── popup.py           # 全屏下班提醒
│       ├── widget.py          # 桌面挂件（完整立绘 + 紧凑胶囊 + 天气联动）
│       ├── health_cards.py    # 久坐 / 喝水提醒卡片（支持皮肤同步）
│       ├── settings_window.py # 设置中心
│       └── pages/             # 8 个设置页
├── tests/                     # 单测 / 皮肤测试 / UI 冒烟 / 压测 / 平台实测
├── tools/                     # 离屏截图生成与资源压缩脚本
└── docs/                      # 官网与文档资源
```

---

## 🧪 开发与测试

```bash
pip install -r requirements-dev.txt

pytest                            # 全部用例（含压测）
pytest -m "not slow"              # 跳过压测
pytest tests/test_skins.py -q     # 仅运行皮肤与渲染测试
pytest tests/test_stress.py -s    # 性能基准压测

python tools/screenshots.py       # 重新离屏生成 docs/assets 截图
python tools/optimize_assets.py   # 压缩挂件插画
ruff check .                      # 代码风格检查
```

---

## ❓ 常见问题

- **被控端按 `Esc` 会怎样？** 会立即夺回控制权（安全阀），主控端光标回到屏幕边缘。
- **鼠标跨不过去怎么办？** 确认两台电脑在同一局域网并已连接，在「屏幕布局」中核对方向，可适当调小「边缘触发延时」。
- **拖文件到边缘没反应？** 传送门仅在拖拽文件顶到边缘时触发；也可以「一端 `Ctrl+C` 复制文件 → 另一端粘贴」。
- **会上传任何隐私数据吗？** 不会。跨屏与健康数据均留在本地或局域网内点对点传输，零遥测。

---

## 🗺 路线图

- [x] 跨屏鼠标 / 键盘 / 剪贴板同步
- [x] 拖文件到屏幕边缘跨设备传输 + 局域网发现与配对码
- [x] 12 套主题皮肤 + 2D 贴纸猫咪 + 全皮肤独立天气换装
- [x] 久坐提醒 / 喝水提醒 / 身体水分评估
- [ ] 多设备（3 台以上）网格布局
- [ ] TLS 加密传输
- [ ] macOS / Linux 客户端
- [ ] 社区自定义皮肤包导入

---

## 🤝 贡献与许可

欢迎提交 Issue 与 Pull Request，请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 与[行为准则](CODE_OF_CONDUCT.md)。

如果 WorkOut 帮到了你，欢迎点一个 **Star ⭐** —— 这是对项目最大的支持。

本项目基于 [MIT](LICENSE) 协议开源。跨屏交互灵感来自
[Input Leap](https://github.com/input-leap/input-leap)、[Barrier](https://github.com/debauchee/barrier)
与 [Mouse without Borders](https://www.microsoft.com/en-us/garage/profiles/mousewithoutborders/)。
