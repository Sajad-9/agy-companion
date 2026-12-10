"""Ultra-fast Antigravity lifecycle hook handler for Agy Companion.

Reads hook JSON from stdin, updates companion mood/XP/RGB state atomically,
and emits `{}` on stdout so the agent loop is never blocked.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from state_store import append_history, load_state, resolve_data_dir, save_state


def _tool_phrase(tool_name: str) -> str:
    low = tool_name.lower()
    if "edit" in low or "write" in low:
        return f"Agy is coding ({tool_name})!"
    if "read" in low or "list" in low or "grep" in low:
        return f"Agy is inspecting files ({tool_name})..."
    if "command" in low or "run" in low or "bash" in low:
        return "Agy is running a command!"
    if "search" in low or "web" in low or "browser" in low:
        return "Agy is browsing & researching..."
    return f"Agy ran {tool_name}!"


def main() -> None:
    raw = sys.stdin.read().strip()
    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        payload = {}

    event = str(payload.get("hookEventName") or "")
    data_dir = resolve_data_dir()
    state = load_state(data_dir)

    xp_gain = 0
    mood = state.get("mood", "idle")
    status = state.get("statusText", "Ready")

    if event == "SessionStart":
        mood = "happy"
        status = "Woke up! New chat session started!"
        state["sessionCount"] = int(state.get("sessionCount", 0)) + 1
        state["behavior"] = "auto"
        xp_gain = 10
    elif event == "PreInvocation":
        inv = int(payload.get("invocationNum", 0) or 0)
        mood = "thinking"
        status = "Agy is thinking..." if inv == 0 else f"Agy is reasoning (step {inv + 1})..."
        state["behavior"] = "auto"
        xp_gain = 2
    elif event == "PreToolUse":
        tool_call = payload.get("toolCall") or {}
        tool_name = str(tool_call.get("name") or "tool")
        state["lastTool"] = tool_name
        state["toolCount"] = int(state.get("toolCount", 0)) + 1
        mood = "working"
        status = _tool_phrase(tool_name)
        state["behavior"] = "auto"
        xp_gain = 5
    elif event == "PostToolUse":
        tool_call = payload.get("toolCall") or {}
        tool_name = str(tool_call.get("name") or state.get("lastTool") or "tool")
        state["lastTool"] = tool_name
        state["toolCount"] = int(state.get("toolCount", 0)) + 1
        err = payload.get("error")
        state["behavior"] = "auto"
        if err:
            mood = "error"
            status = f"Uh oh! {tool_name} hit an error!"
            state["errorCount"] = int(state.get("errorCount", 0)) + 1
        else:
            mood = "working"
            status = _tool_phrase(tool_name)
            xp_gain = 6
    elif event == "Stop":
        reason = str(payload.get("terminationReason") or "")
        err = str(payload.get("error") or "")
        state["behavior"] = "auto"
        if err or reason == "ERROR":
            mood = "error"
            status = "Agy stopped on an error!"
        elif reason == "USER_CANCELED":
            mood = "sleepy"
            status = "Paused by you. Resting..."
        else:
            mood = "celebrating"
            status = "Agy sent a reply! Task complete!"
            xp_gain = 15

    state["mood"] = mood
    state["statusText"] = status
    state["lastEvent"] = event or "unknown"
    state["lastAgentActivityAt"] = time.time()
    state["xp"] = int(state.get("xp", 0)) + xp_gain

    auto_colors = state.get("autoColors") or {}
    rgb = state.get("rgb") or {}
    active_hex = str(rgb.get("hex") or "#3B82F6")
    if rgb.get("mode", "auto") == "auto":
        active_hex = str(auto_colors.get(mood, "#3B82F6"))
        rgb["hex"] = active_hex
        state["rgb"] = rgb

    if event:
        append_history(state, event, status, active_hex)

    save_state(state, data_dir)
    sys.stdout.write("{}\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.stdout.write("{}\n")
