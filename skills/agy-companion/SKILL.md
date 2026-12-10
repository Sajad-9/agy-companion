---
name: agy-companion
description: Summon and control the Agy Companion animated pet, side-pane studio, and OpenRGB / ASUS ROG Aura keyboard lighting. Use when the user asks to open the pet, change its skin/size/emotion, or control RGB keyboard colors and effects.
---

# Agy Companion & RGB Control

Use the `agy-companion_companion` MCP server tools to bring the companion to life and control RGB keyboard lighting:

1. **Open / Summon Companion UI (`open_companion`)**:
   - Opens the interactive Side Pane companion (or updates it in-place) featuring the animated pet (`cyber-cat`, `rog-bot`, or `pixel-dragon`), XP bar, resizable scale slider, and live virtual RGB keyboard visualizer.
   - All parameters are optional; call with `{}` for default view or pass `skin`, `size`, or `message`.

2. **Control RGB Keyboard Lighting (`set_rgb_lighting`)**:
   - Accepts a hex color (e.g. `#FF2A6D`) or named preset (`rog`, `cyberpunk`, `matrix`, `ocean`, `sunset`, `violet`, `emerald`, `white`, `off`).
   - Supports effects (`solid`, `pulse`, `wave`, `rainbow`) and `mode` (`manual` to lock a color, or `auto` to let lifecycle hooks drive colors automatically while the agent works).
   - Updates both the virtual keyboard in the UI and any connected hardware via OpenRGB SDK or ASUS Aura SDK.

3. **Trigger Pet Reactions (`pet_react`)**:
   - Set `emotion` (`happy`, `excited`, `thinking`, `alert`, `sleepy`, `party`), `speech` (short bubble message), optional `skin`, and optional `xp_bonus`.
