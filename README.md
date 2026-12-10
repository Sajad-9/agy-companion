<div align="center">

<img src="assets/logo.svg" alt="Agy Companion Logo" width="110" />

# Agy Companion & RGB Studio

**A live, animated coding pet and reactive RGB keyboard studio for Google Antigravity.**

[![License: MIT](https://img.shields.io/badge/License-MIT-06B6D4.svg?style=flat-square)](LICENSE)
[![Antigravity Plugin](https://img.shields.io/badge/Antigravity-MCP_App_%2B_Hooks-A855F7.svg?style=flat-square)](https://antigravity.google)
[![RGB Support](https://img.shields.io/badge/RGB-OpenRGB_%2B_ASUS_Aura-FF2A6D.svg?style=flat-square)](#hardware-rgb-setup-asus-rog--universal)
[![Built With](https://img.shields.io/badge/Built_With-Python_%2B_TypeScript-10B981.svg?style=flat-square)](#architecture)

*Give your AI coding agent a reactive side-pane companion that celebrates builds, sweats on errors, levels up as you ship code, and syncs your real **ASUS ROG / OpenRGB** keyboard lighting in real time.*

</div>

---

## ✨ Why Install Agy Companion?

* **🐱 4 Animated Procedural Pets** — Switch live between **Cyber-Cat**, **ROG Mech-Bot**, **Pixel Dragon**, and **Agy Mascot** (60fps HTML5 Canvas animations, blinking, tail/wing/orbital physics, particles, and WebAudio synth chirps).
* **🐾 Pop-Out Floating Desktop Pet** — Launch a transparent, draggable, always-on-top **Tkinter Desktop Pet** (`🐾 Pop Out`) that sits or roams right over your Antigravity window and reacts live to agent hooks (plus a **Mini Mode** in the Side Pane!).
* **📏 Resizable & Interactive** — Scale your companion from `0.6x` to `1.8x` right in the Antigravity Side Pane, click to **boop** for `+5 XP`, and level up as your agent runs tools and completes tasks.
* **⌨️ Live Virtual RGB Keyboard (Works Everywhere)** — No RGB hardware? No problem! A 60% mechanical RGB keyboard visualizer glows in real time inside the Side Pane and types alongside your agent.
* **⚡ Real Hardware RGB Sync (ASUS ROG Direct HID, OpenRGB & Aura)** — Automatically talks directly to **ASUS ROG / TUF laptops (`VID 0x0B05`)** over USB HID (even with Armoury Crate installed!), or connects to **OpenRGB SDK** (`:6742`) / **ASUS Aura SDK**. Plus tell Antigravity directly: *"Set my keyboard to cyberpunk pink."*
* **🪝 Zero-Lag Lifecycle Hooks** — Pure stdlib hook handler reacts to `SessionStart`, `PreInvocation`, `PostToolUse`, and `Stop` events without slowing down the agent loop or interfering with tool permissions.

---

## 🎨 Automatic Hook Color Modes

When **Auto Hook Sync** is enabled, both your pet and your keyboard lighting react to what Antigravity is doing:

| Agent Event | Pet Mood | Default RGB Glow |
| :--- | :--- | :--- |
| `SessionStart` | Happy | `#38BDF8` Sky Blue |
| `PreInvocation` (Thinking) | Thinking (orbiting orbs) | `#A855F7` Neon Violet |
| `PostToolUse` (Tools & Edits) | Working (typing sparks) | `#06B6D4` Cyber Cyan |
| `PostToolUse` / `Stop` (Error) | Alert / Error shake | `#EF4444` Crimson Flash |
| `Stop` (Task Complete) | Celebrating (confetti) | `#10B981` Emerald Pulse |

---

## 🚀 Quick Install (1 Minute)

### Prerequisites
* [Google Antigravity](https://antigravity.google)
* **Python 3.10+** and **[uv](https://docs.astral.sh/uv/)** (`irm https://astral.sh/uv/install.ps1 | iex` on Windows, or `curl -LsSf https://astral.sh/uv/install.sh | sh` on macOS/Linux)

### Windows (PowerShell)
```powershell
git clone https://github.com/Sajad-9/agy-companion.git
cd agy-companion
.\install.ps1
```

### macOS / Linux
```bash
git clone https://github.com/Sajad-9/agy-companion.git
cd agy-companion
chmod +x install.sh && ./install.sh
```

Then open Antigravity and try any of these prompts (or open **Agy Companion** from the Side Pane `+` menu / Left Sidebar):
* *"Open my Agy Companion pet and RGB studio"*
* *"Set my keyboard RGB to cyberpunk neon pink"*
* *"Switch my companion skin to ROG Mech-Bot and celebrate!"*
* *"Resume auto RGB hook sync"*

---

## ⚡ Hardware RGB Setup (ASUS ROG & Universal)

Agy Companion works **out of the box** with the built-in Virtual RGB Keyboard. To mirror those colors onto your physical laptop/desktop RGB lighting:

### Option A: ASUS ROG Laptops (Automatic — Zero Extra Software!)
Modern ASUS ROG / TUF laptops (e.g., ROG Strix G16 `0x0B05:0x19B6`) expose the ASUS Aura USB HID interface (`0xFF31 / 0x79`) directly. Agy Companion detects and controls it out of the box—even with Armoury Crate running!

### Option B: OpenRGB (Universal — Razer, Corsair, Logitech, MSI, Keychron, Desktops)
1. Download and launch **[OpenRGB](https://openrgb.org/)**. *(Run as Administrator on first launch on Windows so hardware drivers initialize.)*
2. Verify your keyboard/laptop lights appear in OpenRGB.
3. Open the **SDK Server** tab and click **Start Server** (default port `6742`).
4. Click **Test Hardware Flash** inside the Agy Companion panel — your keyboard will sync immediately!

### Option C: ASUS Aura COM SDK (Legacy Windows)
If your setup registers the legacy `aura.sdk.1` COM interface (`LightingService`), Agy Companion auto-detects it as a fallback.

---

## 🛠️ Architecture

```text
Antigravity Lifecycle Hooks (hooks.json)
   └─▶ server/hook_handler.py  ──(atomic write)──▶  PLUGIN_DATA/state.json
                                                           │
Antigravity MCP App Iframe (dist/companion.html)           ▼
   └─▶ @modelcontextprotocol/ext-apps ◀──▶ server/server.py (MCPServer + watcher)
                                                           │
                                                           ▼
                                              server/rgb_bridge.py
                                       (OpenRGB :6742 / Aura COM / Virtual)
```

### Repository Layout
* `plugin.json` — Antigravity plugin manifest & starter prompts
* `hooks.json` — Lifecycle event hooks (`SessionStart`, `PreInvocation`, `PostToolUse`, `Stop`)
* `mcp_config.json` — MCP server launch config via `uv`
* `server/` — Python MCP server, atomic `state_store.py`, fast `hook_handler.py`, and `rgb_bridge.py`
* `ui/` — TypeScript + Canvas + `@modelcontextprotocol/ext-apps` source bundled via `esbuild` into `dist/companion.html`
* `skills/` & `rules/` — Teaches Antigravity when and how to summon the pet and control your RGB lights

---

## 🧑‍💻 Developing & Customizing

Want to add a new pet skin, custom RGB preset, or sound effect?

```bash
cd ui
npm install
npm run build   # Bundles ui/src/* into single-file dist/companion.html
```

Then re-run `.\install.ps1` (or `./install.sh`) to sync updates into `~/.gemini/config/plugins/agy-companion/`.

---

<div align="center">
Built with ❤️ by <a href="https://github.com/Sajad-9">Sajad Hoseini</a> • If your keyboard lit up or your Cyber-Cat made you smile, drop a ⭐!
</div>
