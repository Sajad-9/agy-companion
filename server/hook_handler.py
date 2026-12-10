"""Ultra-fast Antigravity lifecycle hook handler for Agy Companion.

Reads hook JSON from stdin, updates companion mood/XP/RGB state atomically,
and emits `{}` on stdout so the agent loop is never blocked.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from state_store import append_history, load_state, resolve_data_dir, save_state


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
        status = "New session started! Let's build!"
        state["sessionCount"] = int(state.get("sessionCount", 0)) + 1
        xp_gain = 10
    elif event == "PreInvocation":
        inv = int(payload.get("invocationNum", 0) or 0)
        mood = "thinking"
        status = "Thinking through the next step..." if inv == 0 else f"Reasoning (step {inv + 1})..."
        xp_gain = 2
    elif event == "PreToolUse":
        tool_call = payload.get("toolCall") or {}
        tool_name = str(tool_call.get("name") or "tool")
        state["lastTool"] = tool_name
        state["toolCount"] = int(state.get("toolCount", 0)) + 1
        mood = "working"
        status = f"Running {tool_name}..."
        xp_gain = 5
    elif event == "PostToolUse":
        tool_call = payload.get("toolCall") or {}
        tool_name = str(tool_call.get("name") or state.get("lastTool") or "tool")
        state["lastTool"] = tool_name
        state["toolCount"] = int(state.get("toolCount", 0)) + 1
        err = payload.get("error")
        if err:
            mood = "error"
            status = f"{tool_name} hit an issue!"
            state["errorCount"] = int(state.get("errorCount", 0)) + 1
        else:
            mood = "working"
            status = f"Completed {tool_name}"
            xp_gain = 6
    elif event == "Stop":
        reason = str(payload.get("terminationReason") or "")
        err = str(payload.get("error") or "")
        if err or reason == "ERROR":
            mood = "error"
            status = "Stopped on an error."
        elif reason == "USER_CANCELED":
            mood = "sleepy"
            status = "Paused by user."
        else:
            mood = "celebrating"
            status = "Task complete! Waiting for you."
            xp_gain = 15

    state["mood"] = mood
    state["statusText"] = status
    state["lastEvent"] = event or "unknown"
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
        # Never break the agent loop if a hook fails
        sys.stdout.write("{}\n")
