"""Universal RGB hardware bridge: OpenRGB SDK + ASUS Aura SDK + Virtual preview."""

from __future__ import annotations

import os
import re
import socket
import sys
from typing import Any

RGB_PRESETS: dict[str, str] = {
    "rog": "#FF0028",
    "cyberpunk": "#FF2A6D",
    "neon": "#FF2A6D",
    "matrix": "#00FF66",
    "emerald": "#10B981",
    "ocean": "#06B6D4",
    "cyan": "#06B6D4",
    "violet": "#A855F7",
    "purple": "#A855F7",
    "blue": "#3B82F6",
    "sunset": "#F97316",
    "gold": "#F59E0B",
    "white": "#F8FAFC",
    "off": "#000000",
}

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def normalize_color(value: str | None) -> tuple[str, str]:
    """Resolve a hex code or named preset to (#RRGGBB, preset_name)."""
    if not value:
        return "#3B82F6", "custom"
    cleaned = value.strip().lower()
    if cleaned in RGB_PRESETS:
        return RGB_PRESETS[cleaned], cleaned
    match = _HEX_RE.match(cleaned)
    if match:
        return f"#{match.group(1).upper()}", "custom"
    raise ValueError(
        f"Unknown color '{value}'. Pass a 6-digit hex like '#FF2A6D' or a preset: {', '.join(RGB_PRESETS)}."
    )


def hex_to_rgb(hex_color: str, brightness: int = 100) -> tuple[int, int, int]:
    """Convert #RRGGBB and 0..100 brightness into (r, g, b)."""
    clean = hex_color.lstrip("#")
    scale = max(0, min(100, int(brightness))) / 100.0
    r = int(int(clean[0:2], 16) * scale)
    g = int(int(clean[2:4], 16) * scale)
    b = int(int(clean[4:6], 16) * scale)
    return r, g, b


def _is_port_open(host: str, port: int, timeout: float = 0.08) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


class RGBBridge:
    """Manages hardware RGB output across OpenRGB and ASUS Aura SDK."""

    def __init__(self) -> None:
        self.openrgb_host = os.environ.get("OPENRGB_HOST", "127.0.0.1")
        self.openrgb_port = int(os.environ.get("OPENRGB_PORT", "6742"))
        self._client: Any = None
        self._aura: Any = None

    def _try_openrgb(self, r: int, g: int, b: int) -> dict[str, Any] | None:
        if not _is_port_open(self.openrgb_host, self.openrgb_port):
            self._client = None
            return None
        try:
            from openrgb import OpenRGBClient
            from openrgb.utils import RGBColor

            if self._client is None:
                self._client = OpenRGBClient(
                    self.openrgb_host,
                    self.openrgb_port,
                    name="Agy Companion",
                )
            devices = list(self._client.devices)
            color = RGBColor(r, g, b)
            names: list[str] = []
            for dev in devices:
                names.append(dev.name)
                try:
                    # Prefer direct/custom mode if available so set_color sticks
                    for mode in getattr(dev, "modes", []):
                        if mode.name.lower() in ("direct", "static", "custom"):
                            dev.set_mode(mode)
                            break
                except Exception:
                    pass
                try:
                    dev.set_color(color)
                except Exception:
                    pass
            return {
                "backend": "openrgb",
                "connected": len(names) > 0,
                "devices": names,
                "lastError": "",
            }
        except Exception as exc:
            self._client = None
            return {
                "backend": "openrgb",
                "connected": False,
                "devices": [],
                "lastError": str(exc),
            }

    def _try_aura_com(self, r: int, g: int, b: int) -> dict[str, Any] | None:
        if sys.platform != "win32":
            return None
        try:
            import win32com.client  # type: ignore[import-not-found]
        except ImportError:
            return None
        try:
            if self._aura is None:
                self._aura = win32com.client.Dispatch("aura.sdk.1")
                self._aura.SwitchMode()
            devices = self._aura.Enumerate(0)
            # ASUS Aura SDK uses 0x00BBGGRR (BGR packed uint32)
            aura_color = (b << 16) | (g << 8) | r
            names: list[str] = []
            for dev in devices:
                names.append(str(dev.Name))
                lights = dev.Lights
                for idx in range(lights.Count):
                    lights(idx).Color = aura_color
                dev.Apply()
            return {
                "backend": "aura",
                "connected": len(names) > 0,
                "devices": names,
                "lastError": "",
            }
        except Exception as exc:
            self._aura = None
            err_msg = str(exc)
            if "Invalid class string" in err_msg:
                return None
            return {
                "backend": "aura",
                "connected": False,
                "devices": [],
                "lastError": err_msg,
            }

    def apply_color(self, hex_color: str, brightness: int = 100) -> dict[str, Any]:
        """Push an RGB update to any connected hardware, or fall back to virtual mode."""
        r, g, b = hex_to_rgb(hex_color, brightness)

        openrgb_status = self._try_openrgb(r, g, b)
        if openrgb_status and openrgb_status.get("connected"):
            return openrgb_status

        aura_status = self._try_aura_com(r, g, b)
        if aura_status and aura_status.get("connected"):
            return aura_status

        last_err = ""
        if openrgb_status and openrgb_status.get("lastError"):
            last_err = openrgb_status["lastError"]
        elif aura_status and aura_status.get("lastError"):
            last_err = aura_status["lastError"]

        return {
            "backend": "virtual",
            "connected": False,
            "devices": [],
            "lastError": last_err,
        }
