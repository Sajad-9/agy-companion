"""MCP Server + App UI host for Agy Companion & RGB Studio."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rgb_bridge import RGBBridge, normalize_color  # noqa: E402
from state_store import append_history, load_state, resolve_data_dir, save_state  # noqa: E402

APP_URI = "ui://companion/app.html"
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HTML_PATH = PLUGIN_ROOT / "dist" / "companion.html"

VALID_SKINS = ("cyber-cat", "rog-bot", "pixel-dragon")
VALID_EFFECTS = ("solid", "pulse", "wave", "rainbow")
VALID_EMOTIONS = (
    "happy",
    "excited",
    "thinking",
    "working",
    "alert",
    "sleepy",
    "party",
    "celebrating",
    "idle",
)

_PARSER = argparse.ArgumentParser(add_help=False)
_PARSER.add_argument("--data-dir", default=None)
_ARGS, _ = _PARSER.parse_known_args()
DATA_DIR = resolve_data_dir(_ARGS.data_dir)

_STATE_LOCK = threading.Lock()
_RGB_BRIDGE = RGBBridge()

mcp = MCPServer("Agy Companion")


def _tool_result(text: str, state: dict[str, Any]) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structuredContent=state,
    )


def _load_app_html() -> str:
    override = os.environ.get("AGY_COMPANION_HTML")
    target = Path(override) if override else DEFAULT_HTML_PATH
    if not target.exists():
        return (
            "<!DOCTYPE html><html><body style='font-family:sans-serif;padding:16px;'>"
            "<h3>Agy Companion UI bundle missing</h3>"
            "<p>Build <code>ui/</code> or ensure <code>dist/companion.html</code> exists.</p>"
            "</body></html>"
        )
    return target.read_text(encoding="utf-8")


def _sync_hardware_locked(state: dict[str, Any]) -> dict[str, Any]:
    rgb = state.get("rgb") or {}
    hex_color = str(rgb.get("hex") or "#3B82F6")
    brightness = int(rgb.get("brightness", 100))
    hw = _RGB_BRIDGE.apply_color(hex_color, brightness)
    state["hardware"] = hw
    return hw


def _rgb_watcher_loop() -> None:
    """Background daemon that mirrors hook-triggered state.json updates to RGB hardware."""
    last_key: tuple[str, int, float] | None = None
    while True:
        try:
            with _STATE_LOCK:
                state = load_state(DATA_DIR)
                rgb = state.get("rgb") or {}
                hex_color = str(rgb.get("hex") or "#3B82F6")
                brightness = int(rgb.get("brightness", 100))
                updated_at = float(state.get("updatedAt", 0.0))
                key = (hex_color, brightness, updated_at)
                if key != last_key:
                    prev_hw = state.get("hardware")
                    hw = _RGB_BRIDGE.apply_color(hex_color, brightness)
                    if hw != prev_hw:
                        state["hardware"] = hw
                        save_state(state, DATA_DIR)
                    last_key = (hex_color, brightness, float(state.get("updatedAt", updated_at)))
        except Exception:
            pass
        time.sleep(0.2)


@mcp.resource(
    APP_URI,
    name="Agy Companion Studio",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {"prefersBorder": False}},
)
def companion_html() -> str:
    """Serve the self-contained MCP App HTML document."""
    return _load_app_html()


@mcp.tool(
    name="open_companion",
    title="Open Agy Companion",
    meta={
        "ui": {"resourceUri": APP_URI},
        "com.google.antigravity/ui": {
            "entrypoints": [
                {"type": "aux_pane", "title": "Agy Companion"},
                {"type": "global", "title": "Agy Companion"},
            ]
        },
    },
)
def open_companion(
    skin: str | None = None,
    size: float | None = None,
    message: str | None = None,
) -> CallToolResult:
    """Open or update the Agy Companion side-pane pet and RGB studio."""
    with _STATE_LOCK:
        state = load_state(DATA_DIR)
        if skin and skin in VALID_SKINS:
            state["skin"] = skin
        if size is not None:
            state["size"] = max(0.6, min(1.8, float(size)))
        if message:
            state["statusText"] = message[:120]
            state["mood"] = "happy"
        _sync_hardware_locked(state)
        saved = save_state(state, DATA_DIR)

    hw = saved["hardware"]
    hw_desc = (
        f"{hw['backend']} ({', '.join(hw['devices'])})"
        if hw.get("connected")
        else "virtual preview (start OpenRGB SDK on port 6742 for live ROG/hardware sync)"
    )
    return _tool_result(
        (
            f"Agy Companion active — Skin: {saved['skin']}, Level {saved['level']} "
            f"({saved['xp']} XP), Mood: {saved['mood']}, RGB: {saved['rgb']['hex']} ({hw_desc})."
        ),
        saved,
    )


@mcp.tool(
    name="set_rgb_lighting",
    title="Set RGB Keyboard Lighting",
)
def set_rgb_lighting(
    color: str = "cyberpunk",
    effect: str = "pulse",
    mode: str = "manual",
    brightness: int = 100,
    reason: str | None = None,
) -> CallToolResult:
    """Set the virtual & hardware RGB keyboard color/effect, or return to auto hook sync."""
    mode_norm = "auto" if mode.strip().lower() == "auto" else "manual"
    effect_norm = effect.strip().lower() if effect.strip().lower() in VALID_EFFECTS else "pulse"
    bright_norm = max(0, min(100, int(brightness)))

    with _STATE_LOCK:
        state = load_state(DATA_DIR)
        if mode_norm == "auto":
            mood = str(state.get("mood") or "idle")
            hex_color = str((state.get("autoColors") or {}).get(mood, "#3B82F6"))
            preset = "auto"
            state["statusText"] = reason[:120] if reason else "RGB synced to live agent hooks!"
        else:
            hex_color, preset = normalize_color(color)
            state["statusText"] = reason[:120] if reason else f"RGB set to {color} ({hex_color})"

        state["rgb"] = {
            "mode": mode_norm,
            "hex": hex_color,
            "effect": effect_norm,
            "brightness": bright_norm,
            "preset": preset,
        }
        state["mood"] = "excited" if mode_norm == "manual" else state.get("mood", "idle")
        state["xp"] = int(state.get("xp", 0)) + 5
        append_history(state, "RGB", state["statusText"], hex_color)
        hw = _sync_hardware_locked(state)
        saved = save_state(state, DATA_DIR)

    hw_msg = (
        f"Synced to {hw['backend']}: {', '.join(hw['devices'])}"
        if hw.get("connected")
        else "Applied to Virtual RGB Keyboard (no OpenRGB/Aura server detected locally)."
    )
    return _tool_result(
        f"RGB updated -> {hex_color} | mode={mode_norm} | effect={effect_norm} | {hw_msg}",
        saved,
    )


@mcp.tool(
    name="pet_react",
    title="Trigger Pet Reaction",
)
def pet_react(
    emotion: str = "happy",
    speech: str = "Nice work!",
    skin: str | None = None,
    xp_bonus: int = 15,
) -> CallToolResult:
    """Make the companion pet play an emotion animation, show a speech bubble, and gain XP."""
    emo = emotion.strip().lower()
    if emo not in VALID_EMOTIONS:
        emo = "happy"
    bonus = max(0, min(50, int(xp_bonus)))

    with _STATE_LOCK:
        state = load_state(DATA_DIR)
        if skin and skin in VALID_SKINS:
            state["skin"] = skin
        state["mood"] = emo
        state["statusText"] = speech[:120]
        state["xp"] = int(state.get("xp", 0)) + bonus
        if (state.get("rgb") or {}).get("mode", "auto") == "auto":
            state["rgb"]["hex"] = str((state.get("autoColors") or {}).get(emo, "#10B981"))
            _sync_hardware_locked(state)
        append_history(state, "Pet", f"{emo}: {speech}", state["rgb"]["hex"])
        saved = save_state(state, DATA_DIR)

    return _tool_result(
        f"Companion reacted ({emo}): \"{speech}\" (+{bonus} XP -> Lv.{saved['level']})",
        saved,
    )


@mcp.tool(meta={"ui": {"visibility": ["app"]}})
def app_get_state() -> CallToolResult:
    """App-only polling endpoint returning full live companion & RGB state."""
    with _STATE_LOCK:
        state = load_state(DATA_DIR)
    return _tool_result("ok", state)


@mcp.tool(meta={"ui": {"visibility": ["app"]}})
def app_update_prefs(
    skin: str | None = None,
    size: float | None = None,
    rgb_mode: str | None = None,
    manual_hex: str | None = None,
    effect: str | None = None,
    brightness: int | None = None,
    sound_enabled: bool | None = None,
) -> CallToolResult:
    """App-only tool for updating companion preferences and RGB settings from the UI."""
    with _STATE_LOCK:
        state = load_state(DATA_DIR)
        if skin and skin in VALID_SKINS:
            state["skin"] = skin
        if size is not None:
            state["size"] = round(max(0.6, min(1.8, float(size))), 2)
        if sound_enabled is not None:
            state["soundEnabled"] = bool(sound_enabled)

        rgb = state.get("rgb") or {}
        if rgb_mode in ("auto", "manual"):
            rgb["mode"] = rgb_mode
        if effect and effect in VALID_EFFECTS:
            rgb["effect"] = effect
        if brightness is not None:
            rgb["brightness"] = max(0, min(100, int(brightness)))
        if manual_hex:
            hex_color, preset = normalize_color(manual_hex)
            rgb["hex"] = hex_color
            rgb["preset"] = preset
            rgb["mode"] = "manual"
        elif rgb.get("mode") == "auto":
            mood = str(state.get("mood") or "idle")
            rgb["hex"] = str((state.get("autoColors") or {}).get(mood, "#3B82F6"))
            rgb["preset"] = "auto"

        state["rgb"] = rgb
        _sync_hardware_locked(state)
        saved = save_state(state, DATA_DIR)

    return _tool_result("updated", saved)


@mcp.tool(meta={"ui": {"visibility": ["app"]}})
def app_pet_boop() -> CallToolResult:
    """App-only tool when user pets or boops the companion in the UI."""
    with _STATE_LOCK:
        state = load_state(DATA_DIR)
        state["petCount"] = int(state.get("petCount", 0)) + 1
        state["xp"] = int(state.get("xp", 0)) + 5
        state["mood"] = "happy"
        state["statusText"] = f"Purr~ (+5 XP! Petted {state['petCount']}x)"
        append_history(state, "Boop", state["statusText"], state["rgb"]["hex"])
        saved = save_state(state, DATA_DIR)
    return _tool_result("booped", saved)


@mcp.tool(meta={"ui": {"visibility": ["app"]}})
def app_test_rgb(hex_color: str = "#FF0028") -> CallToolResult:
    """App-only tool to probe OpenRGB / ASUS Aura hardware right from the UI."""
    with _STATE_LOCK:
        state = load_state(DATA_DIR)
        norm_hex, preset = normalize_color(hex_color)
        state["rgb"]["hex"] = norm_hex
        state["rgb"]["preset"] = preset
        state["rgb"]["mode"] = "manual"
        hw = _sync_hardware_locked(state)
        state["statusText"] = (
            f"Hardware synced: {', '.join(hw['devices'])}"
            if hw.get("connected")
            else "Virtual RGB active (OpenRGB SDK not detected on :6742)"
        )
        append_history(state, "RGB Test", state["statusText"], norm_hex)
        saved = save_state(state, DATA_DIR)
    return _tool_result("tested", saved)


def main() -> None:
    watcher = threading.Thread(target=_rgb_watcher_loop, daemon=True)
    watcher.start()
    mcp.run()


if __name__ == "__main__":
    main()
