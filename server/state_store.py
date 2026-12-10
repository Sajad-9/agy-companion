"""Shared atomic state persistence for Agy Companion hooks and MCP server."""

from __future__ import annotations

import copy
import json
import os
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

DEFAULT_STATE: dict[str, Any] = {
    "skin": "cyber-cat",
    "size": 1.0,
    "mood": "idle",
    "statusText": "Ready to code together!",
    "lastTool": "",
    "lastEvent": "init",
    "xp": 0,
    "level": 1,
    "toolCount": 0,
    "sessionCount": 0,
    "errorCount": 0,
    "petCount": 0,
    "soundEnabled": True,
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
