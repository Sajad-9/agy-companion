"""MCP Server + App UI host for Agy Companion & RGB Studio."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rgb_bridge import RGBBridge, normalize_color  # noqa: E402
from state_store import (  # noqa: E402
    append_history,
    load_state,
    pick_boop_line,
    react_to_words,
    resolve_data_dir,
    save_state,
)

APP_URI = "ui://companion/app.html"
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HTML_PATH = PLUGIN_ROOT / "dist" / "companion.html"
DESKTOP_PET_SCRIPT = Path(__file__).resolve().parent / "desktop_pet.py"

VALID_SKINS = ("cyber-cat", "rog-bot", "pixel-dragon", "agy-orb")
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
PID_FILE = DATA_DIR / "desktop_pet.pid"

_STATE_LOCK = threading.Lock()
_RGB_BRIDGE = RGBBridge()

mcp = MCPServer("Agy Companion")


def _is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                return False
            exit_code = ctypes.c_ulong()
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            kernel32.CloseHandle(handle)
            return bool(ok and exit_code.value == 259)  # STILL_ACTIVE
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _desktop_pet_running() -> tuple[bool, int | None]:
    if not PID_FILE.exists():
        return False, None
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return False, None
    if _is_pid_alive(pid):
        return True, pid
    try:
        PID_FILE.unlink(missing_ok=True)
    except OSError:
        pass
    return False, None


def _start_desktop_pet() -> tuple[bool, str]:
    running, pid = _desktop_pet_running()
    if running:
        return True, f"Floating desktop pet already running (PID {pid})."

    # Prefer pythonw on Windows so no console window flashes
    exe = sys.executable
    if sys.platform == "win32":
        pyw = Path(exe).with_name("pythonw.exe")
        if pyw.exists():
            exe = str(pyw)

    kwargs: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True

    try:
        proc = subprocess.Popen([exe, str(DESKTOP_PET_SCRIPT), "--data-dir", str(DATA_DIR)], **kwargs)
        for _ in range(15):
            if proc.poll() is not None:
                return False, f"Desktop pet exited early (code {proc.returncode})."
            ok, new_pid = _desktop_pet_running()
            if ok:
                return True, f"Launched floating desktop pet (PID {new_pid})."
            time.sleep(0.1)
        PID_FILE.write_text(str(proc.pid), encoding="utf-8")
        return True, f"Launched floating desktop pet (PID {proc.pid})."
    except Exception as exc:
        return False, f"Failed to launch desktop pet: {exc}"


def _stop_desktop_pet() -> tuple[bool, str]:
    running, pid = _desktop_pet_running()
    if not running or pid is None:
        return False, "Floating desktop pet is not running."
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, check=False)
        else:
            os.kill(pid, signal.SIGTERM)
        PID_FILE.unlink(missing_ok=True)
    except Exception:
        pass
    return False, "Closed floating desktop pet."


def _with_runtime(state: dict[str, Any]) -> dict[str, Any]:
    running, _ = _desktop_pet_running()
    enriched = dict(state)
    enriched["desktopPetRunning"] = running
    return enriched


def _tool_result(text: str, state: dict[str, Any]) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structuredContent=_with_runtime(state),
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
    effect = str(rgb.get("effect") or "solid")
    hw = _RGB_BRIDGE.apply_color(hex_color, brightness, effect)
    state["hardware"] = hw
    return hw


def _rgb_watcher_loop() -> None:
    """Background daemon that mirrors state.json updates to RGB hardware and handles auto-sleep."""
    last_key: tuple[str, int, str, float] | None = None
    while True:
        try:
            with _STATE_LOCK:
                state = load_state(DATA_DIR)
                now = time.time()
                last_act = float(state.get("lastAgentActivityAt") or 0.0)
                sleep_after = max(15, int(state.get("autoSleepSeconds") or 45))
                if (
                    state.get("behavior", "auto") == "auto"
                    and last_act > 0
                    and (now - last_act) >= sleep_after
                    and state.get("mood") != "sleepy"
                ):
                    state["mood"] = "sleepy"
                    state["statusText"] = "Zzz... Agy is quiet, taking a nap"
                    if (state.get("rgb") or {}).get("mode", "auto") == "auto":
                        state["rgb"]["hex"] = str((state.get("autoColors") or {}).get("sleepy", "#6366F1"))
                    append_history(state, "Sleep", state["statusText"], state["rgb"]["hex"])
                    state = save_state(state, DATA_DIR)

                rgb = state.get("rgb") or {}
                hex_color = str(rgb.get("hex") or "#3B82F6")
                brightness = int(rgb.get("brightness", 100))
                effect = str(rgb.get("effect") or "solid")
                updated_at = float(state.get("updatedAt", 0.0))
                key = (hex_color, brightness, effect, updated_at)
                if key != last_key:
                    prev_hw = state.get("hardware")
                    hw = _RGB_BRIDGE.apply_color(hex_color, brightness, effect)
                    if hw != prev_hw:
                        state["hardware"] = hw
                        save_state(state, DATA_DIR)
                    last_key = (hex_color, brightness, effect, float(state.get("updatedAt", updated_at)))
        except Exception:
            pass
        time.sleep(0.25)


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
        else "virtual preview"
    )
    return _tool_result(
        (
            f"Agy Companion active — Skin: {saved['skin']}, Level {saved['level']} "
            f"({saved['xp']} XP), Mood: {saved['mood']}, RGB: {saved['rgb']['hex']} ({hw_desc})."
        ),
        saved,
    )


@mcp.tool(
    name="toggle_desktop_pet",
    title="Toggle Floating Desktop Pet",
)
def toggle_desktop_pet(action: str = "toggle") -> CallToolResult:
    """Launch, stop, or toggle the transparent always-on-top floating desktop pet window."""
    act = action.strip().lower()
    running, _ = _desktop_pet_running()
    if act == "open" or (act == "toggle" and not running):
        _, msg = _start_desktop_pet()
    elif act == "close" or (act == "toggle" and running):
        _, msg = _stop_desktop_pet()
    else:
        msg = "Floating desktop pet is active." if running else "Floating desktop pet is off."

    with _STATE_LOCK:
        state = load_state(DATA_DIR)
        state["statusText"] = msg[:120]
        append_history(state, "Desktop Pet", msg, state["rgb"]["hex"])
        saved = save_state(state, DATA_DIR)

    return _tool_result(msg, saved)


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
        else "Applied to Virtual RGB Keyboard."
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
        state["lastAgentActivityAt"] = time.time()
        skin = str(state.get("skin") or "cyber-cat")
        state["statusText"] = pick_boop_line(skin)
        if (state.get("rgb") or {}).get("mode", "auto") == "auto":
            state["rgb"]["hex"] = str((state.get("autoColors") or {}).get("happy", "#38BDF8"))
            _sync_hardware_locked(state)
        append_history(state, "Boop", state["statusText"], state["rgb"]["hex"])
        saved = save_state(state, DATA_DIR)
    return _tool_result("booped", saved)


@mcp.tool(meta={"ui": {"visibility": ["app"]}})
def app_set_behavior(behavior: str = "auto") -> CallToolResult:
    """App-only tool to manually change pet state/behavior (auto, roam, sleep, party, work, idle)."""
    beh = behavior.strip().lower()
    mapping = {
        "auto": ("happy", "Back to live Agy sync!", False),
        "roam": ("working", "Exploring the screen!", True),
        "sleep": ("sleepy", "Zzz... Nap mode activated", False),
        "party": ("party", "Party time!! Confetti everywhere!", True),
        "work": ("working", "Typing at lightspeed!", False),
        "idle": ("idle", "Chilling by your chat...", False),
    }
    mood, speech, roam = mapping.get(beh, ("idle", "Ready!", False))
    if beh not in mapping:
        beh = "auto"

    with _STATE_LOCK:
        state = load_state(DATA_DIR)
        state["behavior"] = beh
        state["roam"] = roam
        state["mood"] = mood
        state["statusText"] = speech
        if beh != "sleep":
            state["lastAgentActivityAt"] = time.time()
        if (state.get("rgb") or {}).get("mode", "auto") == "auto":
            state["rgb"]["hex"] = str((state.get("autoColors") or {}).get(mood, "#3B82F6"))
            _sync_hardware_locked(state)
        append_history(state, "State", speech, state["rgb"]["hex"])
        saved = save_state(state, DATA_DIR)
    return _tool_result("behavior_updated", saved)


@mcp.tool(meta={"ui": {"visibility": ["app"]}})
def app_talk_to_pet(message: str = "hi") -> CallToolResult:
    """App-only tool to speak words to the pet and make it react with mood, speech, and XP."""
    text = (message or "").strip()
    if not text:
        return app_pet_boop()
    with _STATE_LOCK:
        state = load_state(DATA_DIR)
        skin = str(state.get("skin") or "cyber-cat")
        mood, reply, xp_gain = react_to_words(text, skin)
        state["mood"] = mood
        state["statusText"] = reply
        state["xp"] = int(state.get("xp", 0)) + xp_gain
        state["behavior"] = "sleep" if mood == "sleepy" else ("party" if mood == "party" else "auto")
        if mood != "sleepy":
            state["lastAgentActivityAt"] = time.time()
        if (state.get("rgb") or {}).get("mode", "auto") == "auto":
            state["rgb"]["hex"] = str((state.get("autoColors") or {}).get(mood, "#3B82F6"))
            _sync_hardware_locked(state)
        append_history(state, "Chat", f"{text[:24]} -> {reply[:40]}", state["rgb"]["hex"])
        saved = save_state(state, DATA_DIR)
    return _tool_result("replied", saved)


@mcp.tool(meta={"ui": {"visibility": ["app"]}})
def app_test_rgb(hex_color: str = "#FF0028") -> CallToolResult:
    """App-only tool to probe OpenRGB / ASUS ROG HID / Aura hardware right from the UI."""
    with _STATE_LOCK:
        state = load_state(DATA_DIR)
        norm_hex, preset = normalize_color(hex_color)
        state["rgb"]["hex"] = norm_hex
        state["rgb"]["preset"] = preset
        state["rgb"]["mode"] = "manual"
        hw = _sync_hardware_locked(state)
        state["statusText"] = (
            f"Hardware synced ({hw['backend']}): {', '.join(hw['devices'])}"
            if hw.get("connected")
            else "Virtual RGB active (no OpenRGB / ASUS ROG HID detected)"
        )
        append_history(state, "RGB Test", state["statusText"], norm_hex)
        saved = save_state(state, DATA_DIR)
    return _tool_result("tested", saved)


@mcp.tool(meta={"ui": {"visibility": ["app"]}})
def app_toggle_desktop_pet() -> CallToolResult:
    """App-only tool to pop out or close the floating desktop pet window."""
    running, _ = _desktop_pet_running()
    if running:
        _, msg = _stop_desktop_pet()
    else:
        _, msg = _start_desktop_pet()
    with _STATE_LOCK:
        state = load_state(DATA_DIR)
        state["statusText"] = msg[:120]
        append_history(state, "Desktop Pet", msg, state["rgb"]["hex"])
        saved = save_state(state, DATA_DIR)
    return _tool_result(msg, saved)


def main() -> None:
    watcher = threading.Thread(target=_rgb_watcher_loop, daemon=True)
    watcher.start()
    mcp.run()


if __name__ == "__main__":
    main()
