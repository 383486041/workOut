<div align="center">

<img src="docs/assets/logo.svg" width="112" alt="WorkOut">

# WorkOut

**On-time off-work reminder · 12 themed skins with weather outfits · Two-PC mouse/keyboard sharing & edge file-drop**

[简体中文](README.md) · [Landing Page](https://383486041.github.io/workOut/) · [Download](https://github.com/383486041/workOut/releases) · [Report an issue](https://github.com/383486041/workOut/issues)

[![License: MIT](https://img.shields.io/badge/License-MIT-5B8CFF?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.9%2B-22D3EE?style=flat-square)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-34D399?style=flat-square)]()
[![Skins](https://img.shields.io/badge/Skins-12%20themes-F59E0B?style=flat-square)](#-12-skins--weather-outfits)
[![Dependencies](https://img.shields.io/badge/deps-PyQt6%20only-5B8CFF?style=flat-square)](requirements.txt)
[![Stars](https://img.shields.io/github/stars/383486041/workOut?style=flat-square&color=FBBF24)](https://github.com/383486041/workOut/stargazers)

</div>

---

**WorkOut** is a lightweight **Windows desktop utility** that bundles the four things office workers need most into one app:

- ⏰ **Leave on time** — full-screen celebration reminder plus an illustrated desktop countdown widget
- 🖱 **Cross-screen link** — one mouse & keyboard for two PCs, and drag files to the screen edge to send them
- 💧 **Health** — sedentary and hydration reminders with a body-water estimate
- 🎨 **12 skins** — restyle the reminder, widget, settings and health cards in one click

> Zero extra dependencies beyond `PyQt6`: input injection, low-level hooks and OLE drag & drop are implemented directly via `ctypes` against the Win32 API — **no drivers, no runtimes, no telemetry**.

## 📖 Contents

| Experience | Getting started |
| --- | --- |
| [✨ Highlights](#-highlights) | [🚀 Quick Start](#-quick-start) |
| [🎨 12 Skins & Weather Outfits](#-12-skins--weather-outfits) | [📊 Benchmarks](#-benchmarks) |
| [⏰ Reminder & Desktop Widget](#-reminder--desktop-widget) | [🏗 Architecture](#-architecture) |
| [🖱 Cross-screen Link](#-cross-screen-link-workout-link) | [🧪 Development](#-development) |
| [💧 Health](#-health) | [❓ FAQ](#-faq) |

---

## ✨ Highlights

| | |
| --- | --- |
| ⏰ **Leave on time**<br>Multiple reminder times, full-screen celebration, progress ring, desktop countdown widget | 🖱 **Cross-screen link**<br>One mouse & keyboard for two PCs, clipboard sync, drag-to-edge file transfer |
| 💧 **Health**<br>Sedentary & hydration reminders, body-water estimate from weight / weather / activity | 🎨 **12 skins**<br>Glass, Comic, Pixel, Touhou Project and cozy scenes, each with weather outfits |

### 🖼 Preview

<table>
<tr>
<td width="50%"><img src="docs/assets/demo.gif" alt="Full-screen reminder"></td>
<td width="50%"><img src="docs/assets/settings-dashboard.png" alt="Settings"></td>
</tr>
<tr>
<td align="center">Full-screen reminder (themes & motion)</td>
<td align="center">Settings center (changes apply instantly)</td>
</tr>
</table>

---

## 🎨 12 Skins & Weather Outfits

Switching skins updates the **full-screen reminder, desktop widget (full illustration & compact pill), settings center and health cards** at once. Every skin ships with a custom background illustration, a transparent cut-out widget, and dedicated **rain / cold / heat outfits**; the default skin adds 8 illustrated 2D cat outfits driven by time and weather.

| Skin | Key | Group | Look & widget |
| --- | --- | --- | --- |
| **Glass** (default) | `glass` | Default | Dark frosted glass, aurora / stardust / galaxy / ink motion, 8 sticker-style cats |
| **Comic** | `comic` | Comic & Pixel | Golden-age yellow/cyan splash art, thick ink outlines, superhero cat |
| **Manga** | `manga` | Comic & Pixel | Pure black & white shonen screentone and speed lines, G-pen cat |
| **Pop** | `pop` | Comic & Pixel | Harajuku candy art, bold plum outlines, heart-glasses cat |
| **Pixel** | `pixel` | Comic & Pixel | 16-bit twilight skyline, sharp 0px RPG dialog boxes, pixel cat |
| **Reimu** | `reimu` | Touhou Project | Hakurei Shrine veranda tea scene, warm washi card, chibi Reimu |
| **Marisa** | `marisa` | Touhou Project | Quiet moonlit broomstick scene, dark starlight-gold card, chibi Marisa |
| **Reimu & Marisa** | `reimari` | Touhou Project | Sunset veranda duo scene, misty warm-white card, chibi duo |
| **Remilia** | `remilia` | Touhou Project | Scarlet Devil Mansion full moon, velvet crimson card, chibi Remilia |
| **Sakuya** | `sakuya` | Touhou Project | Mansion afternoon with pocket watch, silver-navy card, chibi Sakuya |
| **Lo-Fi Café** | `lofi` | Cozy & Calm | Rainy-night café lamp and sleeping cat, espresso dark card, barista cat |
| **Summer Meadow** | `ghibli` | Cozy & Calm | Sunlit hillside bus stop, sage-green card, straw-hat cat |

<div align="center">
<img src="docs/assets/skins-popups.png" width="860" alt="All 12 skins full-screen reminders">
</div>

**Desktop widget (full illustration / compact pill)**

<div align="center">
<img src="docs/assets/skins-widgets-grid.png" width="860" alt="All 12 skins desktop widgets">
<br>
<img src="docs/assets/widgets-compact.png" width="860" alt="All 12 skins compact pill mode">
</div>

<details>
<summary><b>Expand to view all 12 skins × 8 time/weather states (96 rendered widgets)</b></summary>
<br>
<div align="center">
<img src="docs/assets/skins-showcase-long.png" width="860" alt="All 12 skins x 8 states">
</div>
</details>

> **Custom outfits**: drop `pet_<skin-key>_<state>.png` into `app/resources/skins/` to override a state.
> Supported states: `morning` / `noon` / `afternoon` / `evening` / `night` / `rain` / `cold` / `hot`.

---

## ⏰ Reminder & Desktop Widget

| Capability | Details |
| --- | --- |
| **Multiple times + workdays** | e.g. 17:55 pack up, 18:00 clock out; any combination of weekdays |
| **Full-screen reminder** | Live clock, progress ring and confetti; the default skin offers 9 palettes × 5 motion modes |
| **2D desktop widget** | 8 sticker-style cats that follow time and weather; drag-to-remember position, always-on-top, lock, scale and compact pill mode |
| **Snooze & shortcuts** | "5 more minutes", auto-close countdown, `Esc` / `Enter` / `S` shortcuts |
| **Sleep grace** | If the PC slept through the minute, the reminder still fires within 2 minutes |

<div align="center">
<img src="docs/assets/widget-morning.png" width="180" alt="Morning coffee">
<img src="docs/assets/widget-afternoon.png" width="180" alt="Afternoon">
<img src="docs/assets/widget-rain.png" width="180" alt="Rain">
<img src="docs/assets/widget-cold.png" width="180" alt="Cold">
</div>

---

## 🖱 Cross-screen Link (WorkOut Link)

| Capability | Details |
| --- | --- |
| **Shared mouse & keyboard** | Push the cursor against a screen edge to jump to the other PC; keystrokes follow. `Esc` on the controlled PC takes control back instantly |
| **Drag-to-edge file transfer** | Drag a file to the edge, a glowing portal appears, release to send; 256 KB chunks, streaming SHA-256, automatic folder zipping |
| **Clipboard sync** | Text in both directions; copy files on one PC and paste on the other |
| **LAN discovery** | UDP broadcast discovery, one-click connect, optional PIN pairing |

<div align="center">
<img src="docs/assets/link-portal.png" width="86" alt="Edge portal">
<img src="docs/assets/settings-link-transfer.png" width="720" alt="Transfers">
</div>

---

## 💧 Health

| Capability | Details |
| --- | --- |
| **Sedentary reminder** | Configurable 5–120 minutes; 3 minutes without input counts as "stood up"; every reminder comes with a stretch tip |
| **Hydration reminder** | Interval based (10–180 min), stops nagging once the daily goal is met; quick `+150 / +250 / +500 ml` logging |
| **Body-water estimate** | Daily need = weight × 35 ml + activity + heat bonus; expected intake spread across waking hours gives a dehydration percentage with 5 levels and four scores |
| **Local visualisation** | Animated water-filled silhouette, 24-hour drink timeline, 30-day trend, all stored locally in `health.json` |

<div align="center">
<img src="docs/assets/settings-health.png" width="720" alt="Body status">
<br>
<img src="docs/assets/health-sit-card.png" width="440" alt="Sedentary reminder">
<img src="docs/assets/health-water-card.png" width="440" alt="Hydration reminder">
</div>

> The hydration model is a popular-science estimate, **not medical advice**.

### 🧩 Engineering details

- Start with Windows (registry, no admin), single-instance guard, English/Chinese UI
- Automatic config migration from the old flat format, atomic writes
- Paint safety net: a drawing exception can never crash the app
- Idle CPU ≈ 0: the scheduler does a handful of integer comparisons per second; animations only run while visible

---

## 🚀 Quick Start

**Requirements**: Windows 10 / 11; Python 3.9+ when running from source.

### Option 1: Download the EXE (recommended)

Grab `WorkOut.exe` from [Releases](https://github.com/383486041/workOut/releases) and double-click — no Python required.

### Option 2: Run from source

```bash
git clone https://github.com/383486041/workOut.git
cd workOut
pip install -r requirements.txt

python main.py             # launch
python main.py --preview   # preview the full-screen reminder immediately
python main.py --minimized # start minimized to tray
```

### Set up the cross-screen link in 30 seconds

1. **Host**: Settings → Cross-screen Link → enable → role **Host**, note the LAN address.
2. **Client**: enable → role **Client** → click **Connect** next to the host under "LAN devices".
3. Push the mouse to the screen edge to cross over; drag a file to the edge until the portal glows, then release.

> ⚠️ If the other PC has an **administrator** window in the foreground, Windows UIPI blocks input injection — run WorkOut as administrator as well.

---

## 📊 Benchmarks

Measured with `pytest tests/test_stress.py -s` (loopback, Python 3.13 / Windows):

| Scenario | Result |
| --- | --- |
| JSON control frames | **428,000 frames/s** (42.9 MB/s) |
| Binary mouse frames | **1,700,000 frames/s** |
| Edge detection | **1,175,000 checks/s** |
| 4 MB single frame | **269 MB/s** |
| 64 MB file transfer (SHA-256 verified) | **129 MB/s** |
| 40 small files | **0.1 s** (771 KB memory growth, no leak) |
| Mouse event forwarding | **373,000 events/s**, the peer only receives coalesced positions |
| 3-year minute-level scheduler simulation | **782 triggers, exact match** |

---

## 🆚 Comparison

| Feature | WorkOut | Input Leap / Barrier | Mouse without Borders |
| --- | :---: | :---: | :---: |
| Shared mouse/keyboard + clipboard sync | ✅ | ✅ | ✅ |
| **Drag files to the edge to transfer** | ✅ | ❌ | ✅ |
| LAN auto-discovery + pairing code | ✅ | ❌ | Partial |
| Off-work reminder + 12 skins + desktop widget | ✅ | ❌ | ❌ |
| Sedentary / hydration health reminders | ✅ | ❌ | ❌ |
| No driver installation | ✅ | ✅ | ✅ |
| Runtime dependency | PyQt6 only | C++ build required | .NET |
| License | MIT | GPL | Closed source |

---

## 🏗 Architecture

```mermaid
flowchart LR
    subgraph Local PC
        H[Low-level mouse/keyboard hooks] --> S[Session state machine<br/>LOCAL / FORWARD / INJECT]
        S -->|absolute-coordinate frames| T[TCP transport<br/>reader/writer threads + heartbeat + coalescing]
        S --> I[SendInput injection]
        D[OLE drop target<br/>edge portal] --> F[File transfer<br/>chunks + acks + SHA-256]
        C[Clipboard polling] --> S
        F --> T
    end
    subgraph Peer
        T <-->|TCP 24800| T2[Peer transport]
        T2 --> S2[Peer session]
        S2 --> I2[SendInput injection]
    end
    U[UDP broadcast discovery<br/>24801] -.-> T2
```

See [docs/architecture.md](docs/architecture.md) and [docs/protocol.md](docs/protocol.md) for details.

```text
workOut/
├── main.py                    # entry: single-instance guard, wiring, signals
├── app/
│   ├── config.py              # config store (nested / migration / atomic writes)
│   ├── scheduler.py           # off-work scheduling engine
│   ├── health.py              # health & body-water model
│   ├── health_service.py      # reminders & away detection
│   ├── weather.py             # weather service with offline cache
│   ├── autostart.py           # start with Windows (registry)
│   ├── single_instance.py     # named-pipe single-instance guard
│   ├── i18n.py                # English / Chinese
│   ├── resources/
│   │   ├── pets/              # 8 sticker-style 2D cat illustrations
│   │   ├── skins/             # 11 background illustrations + per-state outfits
│   │   └── icons/             # app icons
│   ├── link/                  # cross-screen link (protocol / transport / discovery / hooks / injection / files)
│   └── ui/                    # interface layer
│       ├── skins.py           # 12 skin definitions, QSS and comic primitives
│       ├── assets.py          # illustration loader with per-state support
│       ├── effects.py         # full-screen motion & confetti
│       ├── popup.py           # full-screen reminder
│       ├── widget.py          # desktop widget (full illustration + compact pill + weather)
│       ├── health_cards.py    # sedentary / hydration cards (skin-aware)
│       ├── settings_window.py # settings center
│       └── pages/             # 8 settings pages
├── tests/                     # unit / skin / UI smoke / stress / platform tests
├── tools/                     # offscreen screenshot & asset optimization scripts
└── docs/                      # landing page and docs
```

---

## 🧪 Development

```bash
pip install -r requirements-dev.txt

pytest                            # all tests (including stress)
pytest -m "not slow"              # skip stress tests
pytest tests/test_skins.py -q     # skin & rendering tests only
pytest tests/test_stress.py -s    # performance benchmarks

python tools/screenshots.py       # regenerate docs/assets screenshots
python tools/optimize_assets.py   # compress widget illustrations
ruff check .                      # lint
```

---

## ❓ FAQ

- **What does `Esc` on the controlled PC do?** It takes control back immediately (safety valve); the host cursor returns to the screen edge.
- **The mouse won't cross — what now?** Make sure both PCs are on the same LAN and connected; check the screen layout direction and lower the edge dwell time.
- **Dragging a file to the edge does nothing?** The portal only appears while dragging a file against the edge; you can also copy a file on one PC and paste it on the other.
- **Is any data uploaded?** No. Everything stays local or goes point-to-point over your LAN. Zero telemetry.

---

## 🗺 Roadmap

- [x] Cross-screen mouse / keyboard / clipboard sync
- [x] Drag-to-edge file transfer + LAN discovery & pairing
- [x] 12 skins + sticker cats + per-skin weather outfits
- [x] Sedentary / hydration reminders + body-water estimate
- [ ] 3+ device grid layout
- [ ] TLS-encrypted transport
- [ ] macOS / Linux client
- [ ] Community skin packs

---

## 🤝 Contributing & License

Issues and pull requests are welcome — please read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md) first.

If WorkOut helps you, a **Star ⭐** is the best way to support the project.

Licensed under [MIT](LICENSE). Cross-screen interaction inspired by
[Input Leap](https://github.com/input-leap/input-leap), [Barrier](https://github.com/debauchee/barrier)
and [Mouse without Borders](https://www.microsoft.com/en-us/garage/profiles/mousewithoutborders/).
