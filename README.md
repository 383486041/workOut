<div align="center">

<img src="docs/assets/logo.svg" width="112" alt="WorkOut">

# WorkOut

**准时下班提醒 + 跨设备鼠标键盘 + 把文件拖到屏幕边缘就传到另一台电脑**

[English](README_EN.md) · [官网 / Landing Page](https://383486041.github.io/workOut/) · [报告问题](https://github.com/383486041/workOut/issues)

[![License: MIT](https://img.shields.io/badge/License-MIT-5B8CFF?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.9%2B-22D3EE?style=flat-square)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-34D399?style=flat-square)]()
[![Tests](https://img.shields.io/badge/tests-199%20passing-34D399?style=flat-square)](tests/)
[![Dependencies](https://img.shields.io/badge/deps-PyQt6%20only-5B8CFF?style=flat-square)](requirements.txt)
[![Stars](https://img.shields.io/github/stars/383486041/workOut?style=flat-square&color=FBBF24)](https://github.com/383486041/workOut/stargazers)

</div>

---

## 这是什么

WorkOut 是一款 **Windows 桌面小工具**，把每天都会用到的三件事合在一个应用里：

1. **准时下班** —— 到点全屏提醒，桌面挂件实时倒计时，8 套猫咪装扮随时间和天气自动切换。
2. **跨屏协作** —— 一套鼠标键盘控制两台电脑；**把文件拖到屏幕边缘，松手就传到另一台电脑**。
3. **健康** —— 久坐提醒、喝水提醒，以及基于体重/活动量/气温/摄入量的**身体水分（脱水）评估**。
4. **12 套皮肤** —— 玻璃拟态 / 美漫 / 日漫 / 波普 / 像素 / 灵梦 / 魔理沙 / 灵梦&魔理沙 / 蕾米莉亚 / 十六夜咲夜 / 深夜咖啡馆 / 夏日云野，一键切换整套视觉。

> 零额外依赖：除 PyQt6 外全部基于 `ctypes` 直接调用 Win32 API（SendInput / 低级钩子 / OLE 拖放），不装驱动、不装运行库。

<table>
<tr>
<td width="50%"><img src="docs/assets/demo.gif" alt="全屏下班提醒（主题轮播）"></td>
<td width="50%"><img src="docs/assets/settings-dashboard.png" alt="设置中心"></td>
</tr>
<tr>
<td align="center">到点全屏提醒（7 套主题 + 极光动效）</td>
<td align="center">设置中心（所有更改即时生效）</td>
</tr>
</table>

---

## ✨ 特性一览

### 🖱 跨屏协作（WorkOut Link）

| 能力 | 说明 |
| --- | --- |
| **共享鼠标** | 把光标顶到屏幕边缘即可「跨」到另一台电脑，再顶回来即可返回 |
| **共享键盘** | 跨屏后键盘同步跟随（Esc 可在被控端夺回控制权） |
| **拖文件跨设备** | 拖拽文件顶到屏幕边缘 → 边缘出现「传送门」→ 松手即开始传输 |
| **剪贴板同步** | 文本双向同步；复制文件后另一台电脑可直接粘贴 |
| **局域网自动发现** | 主控端 UDP 广播，从机一键连接，无需记 IP |
| **配对码** | 可选 PIN 校验，只有输对才能接入 |
| **分片 + 校验** | 256KB 分片、确认窗口背压、流式 SHA-256 校验、重名自动去重、目录自动打包 |
| **进度可视化** | 传输列表实时进度、速度，可随时取消 |

<div align="center">
<img src="docs/assets/link-portal.png" width="86" alt="边缘传送门">
<img src="docs/assets/settings-link-transfer.png" width="720" alt="传输列表">
</div>

### ⏰ 下班提醒

| 能力 | 说明 |
| --- | --- |
| **多时间点 + 工作日** | 例如 17:55 收拾工位、18:00 打卡；周一至周日任意组合 |
| **全屏提醒** | 毛玻璃卡片 + 实时时钟 + 今日工时进度环 + 下班彩带；星河主题带流星、水墨主题带笔触 |
| **9 套主题 / 5 种动效** | 极光、落日、午夜、深海、森林、玫瑰、星河、水墨、极简；极光流体 / 星尘粒子 / 星河流动 / 水墨晕染 / 静谧极简 |
| **桌面挂件** | 8 套猫咪装扮（晨间咖啡、午间打盹、午后期待、晚间庆祝、深夜睡帽、雨天、寒冷、酷暑），自动感知时间与天气 |
| **贪睡 / 自动关闭 / 提示音** | 「再忙 5 分钟」、N 秒后自动关闭、快捷键 `Esc` `Enter` `S` |
| **自定义文案与配色** | 标题、副标题、字体、字号、颜色、壁纸、遮罩浓度全部可调，实时预览 |
| **补提醒** | 系统休眠/卡顿错过整分后，2 分钟内仍会提醒 |

<div align="center">
<img src="docs/assets/widget-morning.png" width="180"><img src="docs/assets/widget-afternoon.png" width="180"><img src="docs/assets/widget-evening.png" width="180"><img src="docs/assets/widget-rain.png" width="180">
</div>

### 💧 健康（久坐 / 喝水 / 身体水分）

| 能力 | 说明 |
| --- | --- |
| **久坐提醒** | 连续久坐到点提醒起身（可调 5-120 分钟）；**3 分钟无键鼠输入自动判定为已起身**；每次提醒随机附一条拉伸建议 |
| **喝水提醒** | 间隔提醒（10-180 分钟），今日达标后自动停止打扰；支持 +150 / +250 / +500 ml 与自定义 |
| **身体水分评估** | 每日需水量 = 体重 × 35ml + 活动量 + 高温加成；按清醒时段分摊计算「应喝量」，得出**缺水比例**并分 5 级（充足/良好/轻度/中度/严重） |
| **多维状态评分** | 水分 / 久坐 / 专注力 / 代谢 四项 0-100 评分与解读 |
| **可视化** | 人形剪影 + 流动水面 + 上升气泡的「体内水分」动画；今日 24 小时饮水时间轴；近 30 天趋势线；连续达标天数 |
| **数据本地存储** | `health.json` 记录饮水与起身，跨天自动归档，保留最近 30 天 |

<div align="center">
<img src="docs/assets/settings-health.png" width="720" alt="身体状态">
<br>
<img src="docs/assets/health-sit-card.png" width="440" alt="久坐提醒">
<img src="docs/assets/health-water-card.png" width="440" alt="喝水提醒">
</div>

> 水分模型为科普级估算（体重 × 35 ml + 活动量 + 高温加成，缺水比例 = 缺口 ÷ 总体液量），
> **不构成医疗建议**；如伴随头晕等不适请及时就医。

### 🎨 皮肤（整套视觉一键切换）

| 皮肤 | 风格 |
| --- | --- |
| **玻璃拟态**（默认） | 深色毛玻璃、柔和投影、渐变强调色 |
| **美漫风** | 黄蓝撞色美漫全屏插画、粗黑墨线、硬投影、对话气泡、按压下沉按钮、披风橘猫挂件 |
| **黑白日漫** | 纯黑白少年漫分镜插画、G 笔集中线、细腻网点纸、日漫猫挂件 |
| **波普糖果** | 原宿波普糖果插画、高饱和波点、深紫墨线、爱心墨镜糖果猫挂件 |
| **像素风** | 16-bit 复古日落像素天际线、锐利零圆角 RPG 对话框、硬投影、蓝巾像素猫挂件 |
| **博丽灵梦** | 博丽神社廊下品茶灵梦插画、和纸暖白柔影卡片与绯红点缀、Q 版灵梦挂件 |
| **雾雨魔理沙** | 静谧月夜扫帚魔理沙插画、护眼暗色星金卡片、Q 版魔理沙挂件 |
| **灵梦&魔理沙** | 傍晚神社廊下灵梦&魔理沙双人茶歇插画、柔雾暖白卡片、Q 版双人挂件 |
| **蕾米莉亚** | 红魔馆满月阳台品茶插画、暗绒绯红护眼卡片、Q 版蕾米挂件 |
| **十六夜咲夜** | 红魔馆午后怀表女仆插画、银灰藏蓝卡片、Q 版咲夜挂件 |
| **深夜咖啡馆** | 雨夜暖灯咖啡与眠猫插画、焦糖深咖护眼暗色卡片、咖啡师猫挂件 |
| **夏日云野** | 治愈系夏日草坡公交站插画、清新鼠尾草绿卡片、草帽猫挂件 |

皮肤会同时作用于**全屏提醒、桌面挂件、设置中心与健康提醒卡片**；挂件还会随天气与时段自动换装
（晴天 / 雨天 / 寒冷 / 酷暑四套立绘，默认猫咪共 8 种装扮）。

<div align="center">
<img src="docs/assets/skins-overview.png" width="900" alt="12 套皮肤总览">
<br><br>
<img src="docs/assets/popup-comic.png" width="820" alt="美漫风">
<br>
<img src="docs/assets/popup-manga.png" width="410" alt="黑白日漫">
<img src="docs/assets/popup-pop.png" width="410" alt="波普糖果">
<br>
<img src="docs/assets/popup-pixel.png" width="820" alt="像素风">
<br>
<img src="docs/assets/popup-reimu.png" width="410" alt="博丽灵梦">
<img src="docs/assets/popup-marisa.png" width="410" alt="雾雨魔理沙">
<br>
<img src="docs/assets/popup-reimari.png" width="820" alt="灵梦&魔理沙">
<br>
<img src="docs/assets/popup-remilia.png" width="410" alt="蕾米莉亚">
<img src="docs/assets/popup-sakuya.png" width="410" alt="十六夜咲夜">
<br>
<img src="docs/assets/popup-lofi.png" width="410" alt="深夜咖啡馆">
<img src="docs/assets/popup-ghibli.png" width="410" alt="夏日云野">
<br><br>
<img src="docs/assets/widget-comic.png" width="200" alt="漫画猫挂件">
<img src="docs/assets/widget-manga.png" width="200" alt="日漫猫挂件">
<img src="docs/assets/widget-pop.png" width="200" alt="波普猫挂件">
<img src="docs/assets/widget-pixel.png" width="200" alt="像素猫挂件">
<br>
<img src="docs/assets/widget-reimu.png" width="200" alt="灵梦挂件">
<img src="docs/assets/widget-marisa.png" width="200" alt="魔理沙挂件">
<img src="docs/assets/widget-reimari.png" width="200" alt="灵梦魔理沙挂件">
<br>
<img src="docs/assets/widget-remilia.png" width="200" alt="蕾米莉亚挂件">
<img src="docs/assets/widget-sakuya.png" width="200" alt="咲夜挂件">
<img src="docs/assets/widget-lofi.png" width="200" alt="咖啡馆猫挂件">
<img src="docs/assets/widget-ghibli.png" width="200" alt="草帽猫挂件">
</div>

### 🧩 还有这些

- **开机自启**（注册表，免管理员权限）、**单实例守护**、**中英双语界面**
- **配置自动迁移**：旧版扁平配置自动升级为新版结构
- **绘制安全网**：任何绘制异常都不会让程序崩溃
- **后台零负担**：调度器每秒只做几次整数比较；动效只在可见时运行

---

## 🚀 快速开始

### 方式一：下载 EXE（推荐）

前往 [Releases](https://github.com/383486041/workOut/releases) 下载 `WorkOut.exe`，双击即可运行（无需 Python）。

### 方式二：源码运行

```bash
git clone https://github.com/383486041/workOut.git
cd workOut
pip install -r requirements.txt
python main.py            # 启动
python main.py --preview  # 启动后立即预览全屏提醒
python main.py --minimized
```

### 30 秒用上跨屏协作

1. **主控端**（你面前这台）：设置 → 跨屏协作 → 启用 → 角色选「主控」，记下显示的局域网地址。
2. **从机**（另一台电脑）：同样启用 → 角色选「从机」→ 在「局域网设备」里点主控的 **连接**（或手动填地址）。
3. 把鼠标往屏幕右侧（可在「屏幕布局」里改）一直推 → 光标就「过去」了。
4. 想传文件：把文件拖到屏幕边缘，看到传送门亮起后松手。

> ⚠️ 如果另一台电脑上有以**管理员权限**运行的窗口，Windows 的 UIPI 会阻止注入 —— 请把 WorkOut 也以管理员身份运行。

---

## 📊 性能基准

以下数据来自 `pytest tests/test_stress.py -s`（单机回环，Python 3.13 / Windows）：

| 场景 | 指标 |
| --- | --- |
| JSON 控制帧编解码 | **428,000 帧/秒**（42.9 MB/s） |
| 鼠标二进制帧 | **1,700,000 帧/秒** |
| 边缘检测 | **1,175,000 次/秒** |
| 4MB 单帧吞吐 | **269 MB/s** |
| 64MB 文件传输（含 SHA-256 校验） | **129 MB/s** |
| 40 个小文件并发 | **0.1 秒** |
| 40 次传输后内存增长 | **771 KB**（无泄漏） |
| 鼠标事件转发 | **373,000 事件/秒**，对端只收到合并后的最终位置 |
| 三年分钟级调度模拟 | **782 次触发，与预期完全一致** |

---

## 🆚 和同类工具比

| | WorkOut | Input Leap / Barrier | Mouse without Borders |
| --- | :---: | :---: | :---: |
| 共享鼠标键盘 | ✅ | ✅ | ✅ |
| 剪贴板同步 | ✅ | ✅ | ✅ |
| **拖文件到边缘即传输** | ✅ | ❌ | ✅ |
| 局域网自动发现 | ✅ | ❌（需手动填 IP） | ✅ |
| 配对码 | ✅ | ❌ | ❌ |
| 准时下班提醒 + 桌面挂件 | ✅ | ❌ | ❌ |
| 需要安装驱动 | ❌ | ❌ | ❌ |
| 依赖 | 仅 PyQt6 | C++ / 需编译 | .NET |
| 许可证 | MIT | GPL | 微软自有 |

---

## 🏗 架构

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

- **协议**：长度前缀帧（`4B 长度 + 1B 类型 + 负载`），控制面走 JSON，鼠标走 8 字节二进制帧（绝对坐标，不漂移、不受指针加速影响）。
- **线程模型**：钩子线程只做「是否吞掉事件」的判断；网络读写各一个线程；事件总线把内部事件搬运到 Qt 主线程。
- **零依赖**：全部 Win32 调用通过 `ctypes` 完成，包括手工实现的 COM `IDropTarget`。

📖 详细设计见 [docs/architecture.md](docs/architecture.md) 与 [docs/protocol.md](docs/protocol.md)。

---

## 🗂 项目结构

```
workOut/
├── main.py                    # 入口：单实例、组件装配、信号编排
├── app/
│   ├── config.py              # 配置中心（嵌套结构 / 自动迁移 / 原子写入 / 订阅）
│   ├── scheduler.py           # 调度引擎（纯逻辑 + Qt 包装，可快进压测）
│   ├── health.py              # 健康引擎（水分模型 / 久坐 / 喝水，纯逻辑）
│   ├── health_service.py      # 健康服务（定时器、离开检测、信号）
│   ├── weather.py             # 天气服务（wttr.in + 城市编码，离线缓存）
│   ├── autostart.py           # 开机自启（注册表）
│   ├── single_instance.py     # 单实例守护（命名管道）
│   ├── i18n.py                # 中英双语
│   ├── link/                  # 跨屏协作
│   │   ├── protocol.py        # 线协议
│   │   ├── transport.py       # TCP 连接 / 心跳 / 重连 / 事件总线
│   │   ├── discovery.py       # UDP 广播发现
│   │   ├── edge.py            # 边缘检测与坐标映射（纯逻辑）
│   │   ├── hooks.py           # 低级钩子 + 输入后端抽象
│   │   ├── win_input.py       # SendInput 注入
│   │   ├── clipboard.py       # 剪贴板（文本 + 文件）
│   │   ├── files.py           # 文件分片传输
│   │   ├── drop_target.py     # OLE IDropTarget（ctypes 手工实现）
│   │   ├── session.py         # 会话状态机
│   │   └── manager.py         # Qt 门面
│   └── ui/                    # 界面
│       ├── theme.py           # 设计系统
│       ├── icons.py           # 内联 SVG 图标
│       ├── components.py      # 开关/滑块/卡片/进度环/Toast…
│       ├── effects.py         # 极光背景 / 星尘粒子 / 星河 / 水墨 / 彩带
│       ├── popup.py           # 全屏提醒
│       ├── widget.py          # 桌面挂件
│       ├── tray.py            # 系统托盘
│       ├── link_overlay.py    # 边缘传送门 + 模式提示
│       ├── body_art.py        # 身体水分可视化 / 饮水时间轴 / 趋势线
│       ├── health_cards.py    # 久坐 / 喝水提醒卡片
│       ├── settings_window.py # 设置中心
│       └── pages/             # 8 个设置页
├── tests/                     # 199 项用例：单测 / UI 冒烟 / 压测 / 平台实测
├── tools/                     # 截图生成、资源压缩
└── docs/                      # 官网与文档
```

---

## 🧪 开发

```bash
pip install -r requirements-dev.txt

pytest                      # 全部用例（含压测）
pytest -m "not slow"        # 跳过压测
pytest tests/test_stress.py -s   # 只跑压测，输出基准数据

python tools/screenshots.py       # 重新生成 docs/assets 截图
python tools/optimize_assets.py   # 压缩挂件插画
ruff check .                      # 代码风格
```

CI 会在 Windows 上跑完整测试套件（含真实的 SendInput / 低级钩子 / OLE 拖放 / 剪贴板用例）。

---

## ❓ FAQ

**Q：被控端按 Esc 会怎样？** 会立即夺回控制权（安全阀），主控端光标回到边缘。

**Q：为什么我的鼠标「过不去」？** ① 确认两台电脑在同一局域网且已连接；② 在「屏幕布局」里确认方向；③ 「边缘触发延时」调小可更灵敏。

**Q：拖文件没反应？** 传送门只在拖拽顶到边缘时出现；若 0.7 秒内没有检测到 OLE 拖拽会自动收起。也可用「复制文件（Ctrl+C）→ 另一台电脑粘贴」的方式。

**Q：会不会有数据上传？** 不会。所有数据只在你自己的局域网内点对点传输，代码里没有任何遥测。

**Q：支持 macOS / Linux 吗？** 目前界面与输入注入都是 Windows 专用（Win32 API）。协议层是跨平台的，欢迎 PR。

---

## 🗺 路线图

- [x] 跨屏鼠标 / 键盘 / 剪贴板
- [x] 拖文件到屏幕边缘跨设备传输
- [x] 局域网发现 + 配对码
- [x] 9 套主题 + 8 套挂件装扮
- [x] 久坐提醒 / 喝水提醒 / 身体水分评估
- [ ] 多设备（3 台以上）网格布局
- [ ] TLS 加密传输
- [ ] macOS / Linux 客户端
- [ ] 主题市场（社区主题包）

---

## 🤝 贡献

欢迎任何形式的贡献！请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [行为准则](CODE_OF_CONDUCT.md)。

如果 WorkOut 帮到了你，**点一个 Star ⭐** 就是最大的支持 —— 这能让更多人发现它。

## 📄 许可证

[MIT](LICENSE) © workOut contributors

## 🙏 致谢

灵感来自 [Input Leap](https://github.com/input-leap/input-leap)、[Barrier](https://github.com/debauchee/barrier)、[Mouse without Borders](https://www.microsoft.com/en-us/garage/profiles/mousewithoutborders/) 等优秀项目。图标为项目内原创矢量，猫咪插画为项目内美术资源。
