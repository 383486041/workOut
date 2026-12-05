<div align="center">

<img src="docs/assets/logo.svg" width="112" alt="WorkOut">

# WorkOut

**Leave work on time · One mouse & keyboard across two PCs · Drag a file to the screen edge to send it**

[简体中文](README.md) · [Landing Page](https://383486041.github.io/workOut/) · [Report an issue](https://github.com/383486041/workOut/issues)

[![License: MIT](https://img.shields.io/badge/License-MIT-5B8CFF?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.9%2B-22D3EE?style=flat-square)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Windows-10%20%2F%2011-34D399?style=flat-square)]()
[![Tests](https://img.shields.io/badge/tests-199%20passing-34D399?style=flat-square)](tests/)
[![Dependencies](https://img.shields.io/badge/deps-PyQt6%20only-5B8CFF?style=flat-square)](requirements.txt)
[![Stars](https://img.shields.io/github/stars/383486041/workOut?style=flat-square&color=FBBF24)](https://github.com/383486041/workOut/stargazers)

</div>

---

## What is it?

WorkOut is a **Windows desktop app** that combines three things you use every day:

1. **Leave on time** — a full-screen reminder at off-work time plus a desktop countdown widget with 8 cat outfits that change with the time of day and the weather.
2. **Cross-screen link** — control two computers with one mouse and keyboard, and **drag a file to the screen edge to transfer it to the other machine**.
3. **Health** — sedentary and hydration reminders plus a **body-water (dehydration) estimate** based on weight, activity, temperature and intake.
4. **12 skins** — Glass / Comic / Manga / Pop / Pixel / Reimu / Marisa / Reimu & Marisa / Remilia / Sakuya / Late-night Café / Summer Fields, restyling the whole app in one click.

> Zero extra dependencies: everything beyond PyQt6 is plain `ctypes` against the Win32 API (SendInput, low-level hooks, OLE drag & drop). No drivers, no runtimes.

<table>
<tr>
<td width="50%"><img src="docs/assets/popup-aurora.png" alt="Full-screen reminder"></td>
<td width="50%"><img src="docs/assets/settings-dashboard.png" alt="Settings"></td>
</tr>
</table>

## Features

### 🖱 Cross-screen link

- **Mouse sharing** — push the cursor against a screen edge to jump to the other PC; push back to return.
- **Keyboard sharing** — keystrokes follow the cursor. `Esc` on the controlled PC takes control back.
- **Cross-device file drag** — drag a file to the screen edge, a glowing "portal" appears, release to send it.
- **Clipboard sync** — text in both directions; copy files on one PC and paste on the other.
- **LAN auto-discovery** — the host broadcasts over UDP, the client connects with one click.
- **Pairing code** — optional PIN.
- **Chunked + verified transfers** — 256 KB chunks, ack window back-pressure, streaming SHA-256, name de-duplication, directories are zipped automatically.
- **Live progress** — per-transfer progress and speed, cancellable at any time.

### ⏰ Off-work reminder

- Multiple reminder times and arbitrary workdays.
- Full-screen glass card with live clock, day-progress ring and confetti.
- 9 themes × 5 background animations (aurora flow / stardust / galaxy with shooting stars / ink wash / minimal).
- Desktop widget with 8 cat outfits driven by time and weather.
- Snooze, auto-close, sound, keyboard shortcuts (`Esc` `Enter` `S`).
- Custom text, fonts, colors, wallpaper and overlay — with live preview.
- Missed-minute grace: if the PC slept through the minute, you still get reminded within 2 minutes.

### 💧 Health

- **Sedentary reminder** — configurable 5-120 minutes; **3 minutes without input counts as "stood up"**; every reminder comes with a random stretch tip.
- **Hydration reminder** — interval based (10-180 minutes), stops nagging once the daily goal is met; quick +150 / +250 / +500 ml buttons.
- **Body-water estimate** — daily need = weight × 35 ml + activity + heat bonus; expected intake is spread across waking hours to derive a **dehydration percentage** with 5 levels (optimal / good / mild / moderate / severe).
- **Four scores** — hydration, sedentary, focus and metabolism (0-100) with plain-language interpretation.
- **Visualisation** — an animated human silhouette filled with flowing water and rising bubbles, a 24-hour drink timeline, a 30-day trend line and a streak counter.
- **Local storage** — `health.json` with automatic daily archiving (last 30 days).

<div align="center">
<img src="docs/assets/settings-health.png" width="720" alt="Body status">
<br>
<img src="docs/assets/health-sit-card.png" width="440" alt="Sedentary reminder">
<img src="docs/assets/health-water-card.png" width="440" alt="Hydration reminder">
</div>

> The hydration model is a popular-science estimate, **not medical advice**.

### 🎨 Skins

| Skin | Style |
| --- | --- |
| **Glass** (default) | Dark frosted glass, soft shadows, gradient accents |
| **Comic** | Yellow-blue pop art, thick ink outlines, hard shadows, Ben-Day dots, speed lines, speech bubbles, press-down buttons |
| **Manga** | Pure black & white, screentone paper, speed lines, panel feel |
| **Pop** | Candy colours, big polka dots, purple ink outlines |
| **Pixel** | 16-bit sunset skyline, sharp zero-radius RPG dialog boxes |
| **Reimu** | Hakurei shrine veranda, warm washi cards with scarlet accents |
| **Marisa** | Moonlit broom flight, star-gold dark cards |
| **Reimu & Marisa** | Twin tea break at dusk, misty warm-white cards |
| **Remilia** | Scarlet Devil Mansion full moon, velvet crimson cards |
| **Sakuya** | Mansion afternoon with pocket watch, silver-navy cards |
| **Late-night Café** | Rainy window, warm lamp, sleeping café cat, caramel dark cards |
| **Summer Fields** | Healing summer hillside bus stop, fresh sage-green cards |

A skin restyles the **full-screen reminder, the desktop widget, the settings window and the reminder cards** at once.
Widgets also change outfits with the weather — sunny / rain / cold / hot for every skin, plus 8 time-and-weather costumes for the default cat.

<div align="center">
<img src="docs/assets/skins-overview.png" width="900" alt="12 skins overview">
<br><br>
<img src="docs/assets/popup-comic.png" width="820" alt="Comic skin">
<br>
<img src="docs/assets/popup-manga.png" width="410" alt="Manga skin">
<img src="docs/assets/popup-pop.png" width="410" alt="Pop skin">
<br>
<img src="docs/assets/popup-reimu.png" width="410" alt="Reimu skin">
<img src="docs/assets/popup-marisa.png" width="410" alt="Marisa skin">
<br>
<img src="docs/assets/popup-remilia.png" width="410" alt="Remilia skin">
<img src="docs/assets/popup-sakuya.png" width="410" alt="Sakuya skin">
<br>
<img src="docs/assets/popup-lofi.png" width="410" alt="Late-night Café skin">
<img src="docs/assets/popup-ghibli.png" width="410" alt="Summer Fields skin">
</div>

### 🧩 Extras

- Start with Windows, single-instance guard, English/Chinese UI.
- Automatic config migration from the old flat format.
- Paint safety net: a drawing exception can never crash the app.
- Idle CPU ≈ 0: the scheduler does a handful of integer comparisons per second; animations only run while visible.

## Quick start

### Option 1 — download the EXE

Grab `WorkOut.exe` from [Releases](https://github.com/383486041/workOut/releases) and double-click it.

### Option 2 — run from source

```bash
git clone https://github.com/383486041/workOut.git
cd workOut
pip install -r requirements.txt
python main.py
```

### Cross-screen in 30 seconds

1. **Host** (the PC in front of you): Settings → Cross-screen → Enable → role **Host**; note the LAN address shown.
2. **Client** (the other PC): enable it too, choose **Client**, and click **Connect** next to the host in the discovered-devices list.
3. Push the mouse to the right edge of the screen (configurable in *Screen layout*) — the cursor is now on the other PC.
4. To send a file: drag it to the screen edge and release when the portal lights up.

> ⚠️ Windows UIPI blocks input injection into elevated windows. If the other PC has admin-elevated windows, run WorkOut as administrator too.

## Benchmarks

Measured by `pytest tests/test_stress.py -s` on a single machine (loopback, Python 3.13 / Windows):

| Scenario | Result |
| --- | --- |
| JSON control frames | **428,000 frames/s** (42.9 MB/s) |
| Binary mouse frames | **1,700,000 frames/s** |
| Edge detection | **1,175,000 checks/s** |
| 4 MB single frame | **269 MB/s** |
| 64 MB file transfer (SHA-256 verified) | **129 MB/s** |
| 40 small files | **0.1 s** |
| Memory growth after 40 transfers | **771 KB** (no leak) |
| Mouse event forwarding | **373,000 events/s**, peer receives only the coalesced final position |
| 3-year minute-level scheduler simulation | **782 triggers, exactly as expected** |

## Comparison

| | WorkOut | Input Leap / Barrier | Mouse without Borders |
| --- | :---: | :---: | :---: |
| Mouse & keyboard sharing | ✅ | ✅ | ✅ |
| Clipboard sync | ✅ | ✅ | ✅ |
| **Drag file to edge to transfer** | ✅ | ❌ | ✅ |
| LAN auto-discovery | ✅ | ❌ | ✅ |
| Pairing code | ✅ | ❌ | ❌ |
| Off-work reminder + desktop widget | ✅ | ❌ | ❌ |
| Drivers required | ❌ | ❌ | ❌ |
| Dependencies | PyQt6 only | C++ / build | .NET |
| License | MIT | GPL | proprietary |

## Architecture

- **Protocol**: length-prefixed frames (`4-byte length + 1-byte type + payload`); JSON control plane, 8-byte binary mouse frames with absolute coordinates (no drift, immune to pointer acceleration).
- **Threads**: the hook thread only decides whether to swallow an event; one reader and one writer thread per connection; an event bus marshals internal events to the Qt main thread.
- **No dependencies**: every Win32 call is done through `ctypes`, including a hand-written COM `IDropTarget`.

See [docs/architecture.md](docs/architecture.md) and [docs/protocol.md](docs/protocol.md) for details.

## Development

```bash
pip install -r requirements-dev.txt

pytest                      # everything, including stress tests
pytest -m "not slow"        # skip stress tests
pytest tests/test_stress.py -s   # stress tests with benchmark output

python tools/screenshots.py       # regenerate docs/assets screenshots
python tools/optimize_assets.py   # shrink widget illustrations
ruff check .
```

CI runs the full suite on Windows, including real SendInput / low-level hook / OLE drag & drop / clipboard tests.

## FAQ

**What happens if I press Esc on the controlled PC?** Control is taken back immediately (safety valve).

**Why won't my cursor cross over?** Make sure both PCs are connected on the same LAN, check the direction in *Screen layout*, and lower *Edge dwell* for a snappier feel.

**Nothing happens when I drag a file?** The portal only appears while dragging against the edge and auto-hides after 0.7 s if no OLE drag is detected. You can also copy files (Ctrl+C) and paste on the other PC.

**Does it upload anything?** No. All traffic stays on your own LAN, peer to peer. There is no telemetry in the code.

**macOS / Linux?** The UI and input injection are Windows-specific. The protocol layer is portable — PRs welcome.

## Roadmap

- [x] Cross-screen mouse / keyboard / clipboard
- [x] Drag files to the screen edge to transfer
- [x] LAN discovery + pairing code
- [x] 7 themes + 8 widget outfits
- [x] Sedentary / hydration reminders + body-water estimate
- [ ] Multi-device (3+) grid layout
- [ ] TLS transport
- [ ] macOS / Linux clients
- [ ] Theme marketplace

## Contributing

Contributions of any kind are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).

If WorkOut helps you, **a Star ⭐** is the best support — it helps more people discover the project.

## License

[MIT](LICENSE) © workOut contributors

## Acknowledgements

Inspired by [Input Leap](https://github.com/input-leap/input-leap), [Barrier](https://github.com/debauchee/barrier) and [Mouse without Borders](https://www.microsoft.com/en-us/garage/profiles/mousewithoutborders/). Icons are original vector art; the cat illustrations are original assets of this project.
