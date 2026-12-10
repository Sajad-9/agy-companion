"""Shared atomic state persistence for Agy Companion hooks and MCP server."""

from __future__ import annotations

import copy
import json
import os
import random
import time
from pathlib import Path
from typing import Any

DEFAULT_AUTO_COLORS: dict[str, str] = {
    "idle": "#3B82F6",
    "happy": "#38BDF8",
    "thinking": "#A855F7",
    "working": "#06B6D4",
    "error": "#EF4444",
    "celebrating": "#10B981",
    "excited": "#F59E0B",
    "alert": "#F97316",
    "sleepy": "#6366F1",
    "party": "#FF2A6D",
}

BOOP_LINES: dict[str, list[str]] = {
    "cyber-cat": [
        "Purr~ Keep shipping! (+5 XP)",
        "Meow! Visor calibration feels great!",
        "*happy tail swish* Code faster, human!",
        "Brrr~ Need a coffee break?",
        "Nya! Bugs don't stand a chance!",
    ],
    "rog-bot": [
        "Systems nominal! +5 XP!",
        "RGB overdrive engaged!",
        "Scanning for bugs... zero detected!",
        "ROG thrusters at 110%!",
        "Boop acknowledged, Commander!",
    ],
    "pixel-dragon": [
        "*happy plasma puff* +5 XP!",
        "Feeding me XP makes me stronger!",
        "My wings are ready to deploy!",
        "Roar~! Let's roast those bugs!",
        "*purrs in 8-bit fire*",
    ],
    "agy-orb": [
        "Boop received! Antigravity charged!",
        "Orbiting smoothly at 60fps!",
        "Ready when you are, dev!",
        "Syncing brainwaves... +5 XP!",
        "Whoa, that tickled my ring!",
    ],
}

DEFAULT_STATE: dict[str, Any] = {
    "skin": "cyber-cat",
    "size": 1.0,
    "mood": "idle",
    "behavior": "auto",  # auto | roam | sleep | party | work | idle
    "roam": False,
    "statusText": "Ready to code together!",
    "lastTool": "",
    "lastEvent": "init",
    "lastAgentActivityAt": 0.0,
    "xp": 0,
    "level": 1,
    "toolCount": 0,
    "sessionCount": 0,
    "errorCount": 0,
    "petCount": 0,
    "soundEnabled": True,
    "autoSleepSeconds": 45,
    "autoColors": dict(DEFAULT_AUTO_COLORS),
    "rgb": {
        "mode": "auto",
        "hex": "#3B82F6",
        "effect": "pulse",
        "brightness": 100,
        "preset": "auto",
    },
    "hardware": {
        "backend": "virtual",
        "connected": False,
        "devices": [],
        "lastError": "",
    },
    "history": [],
    "updatedAt": 0.0,
}


def pick_boop_line(skin: str) -> str:
    lines = BOOP_LINES.get(skin, BOOP_LINES["cyber-cat"])
    return random.choice(lines)


def react_to_words(text: str, skin: str) -> tuple[str, str, int]:
    """Generate a mood, speech reply, and XP bonus from user words."""
    low = text.strip().lower()
    if any(w in low for w in ("sleep", "nap", "tired", "night", "rest", "zzz")):
        return "sleepy", "Yawn~ Curling up for a quick nap... Zzz", 3
    if any(w in low for w in ("party", "dance", "celebrate", "woo", "gg", "win", "yay")):
        return "party", "Let's gooo!! Party mode activated!", 10
    if any(w in low for w in ("love", "cute", "good", "nice", "smart", "best", "pet")):
        return "happy", "Aww! You're the best dev ever! <3", 8
    if any(w in low for w in ("work", "code", "build", "hack", "focus", "grind")):
        return "working", "Locked in! Let's crush this task!", 6
    if any(w in low for w in ("bug", "error", "fix", "broken", "crash", "fail")):
        return "alert", "On it! Hunting down that bug right now!", 5
    if any(w in low for w in ("hi", "hello", "hey", "yo", "sup")):
        return "happy", f"Hey there! {skin.replace('-', ' ').title()} reporting for duty!", 4
    if any(w in low for w in ("food", "feed", "pizza", "snack", "coffee", "tea")):
        return "excited", "Yum!! Fuel tanks full — +10 XP!", 10
    return "excited", f'"{text.strip()[:36]}" — heard you loud and clear!', 5


def resolve_data_dir(explicit_dir: str | None = None) -> Path:
    """Resolve persistent data directory for state.json."""
    candidate = explicit_dir or os.environ.get("PLUGIN_DATA")
    if candidate:
        path = Path(candidate)
    else:
        path = Path.home() / ".gemini" / "config" / "plugin-data" / "agy-companion"
    path.mkdir(parents=True, exist_ok=True)
    return path


def state_file_path(data_dir: Path | None = None) -> Path:
    return (data_dir or resolve_data_dir()) / "state.json"


def _merge_defaults(raw: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(DEFAULT_STATE)
    for k, v in raw.items():
        if k in ("autoColors", "rgb", "hardware") and isinstance(v, dict):
            merged[k].update(v)
        else:
            merged[k] = v
    xp = max(0, int(merged.get("xp", 0)))
    merged["xp"] = xp
    merged["level"] = 1 + (xp // 100)
    return merged


def load_state(data_dir: Path | None = None) -> dict[str, Any]:
    """Load state.json safely, falling back to defaults if absent or mid-write."""
    path = state_file_path(data_dir)
    if not path.exists():
        return copy.deepcopy(DEFAULT_STATE)
    for _ in range(4):
        try:
            text = path.read_text(encoding="utf-8")
            if text.strip():
                data = json.loads(text)
                if isinstance(data, dict):
                    return _merge_defaults(data)
        except (OSError, json.JSONDecodeError):
            time.sleep(0.015)
    return copy.deepcopy(DEFAULT_STATE)


def save_state(state: dict[str, Any], data_dir: Path | None = None) -> dict[str, Any]:
    """Atomically persist state.json with Windows-safe replace retries."""
    path = state_file_path(data_dir)
    normalized = _merge_defaults(state)
    normalized["updatedAt"] = time.time()
    tmp_path = path.with_suffix(f".tmp.{os.getpid()}")
    payload = json.dumps(normalized, ensure_ascii=False, indent=2)
    tmp_path.write_text(payload, encoding="utf-8")
    for attempt in range(6):
        try:
            os.replace(tmp_path, path)
            return normalized
        except OSError:
            if attempt == 5:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass
                return normalized
            time.sleep(0.015)
    return normalized


def append_history(state: dict[str, Any], event: str, label: str, color_hex: str) -> None:
    """Keep the most recent 12 companion/hook events."""
    history = list(state.get("history") or [])
    history.insert(
        0,
        {
            "ts": time.strftime("%H:%M:%S"),
            "event": event,
            "label": label[:80],
            "hex": color_hex,
        },
    )
    state["history"] = history[:12]
