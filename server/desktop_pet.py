"""Anti-aliased, per-pixel RGBA transparent floating desktop pet for Agy Companion.

Uses 2x-supersampled Pillow rendering + neon Gaussian glow + Win32 UpdateLayeredWindow
on Windows for smooth edges matching the Side Pane Canvas, with a Tkinter fallback on
macOS/Linux.
"""

from __future__ import annotations

import argparse
import ctypes
import math
import os
import random
import sys
import time
import tkinter as tk
from ctypes import wintypes
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageTk

sys.path.insert(0, str(Path(__file__).resolve().parent))
from state_store import (  # noqa: E402
    append_history,
    load_state,
    pick_boop_line,
    resolve_data_dir,
    save_state,
)

CHROMA = "#010203"


def _hex_to_rgba(hex_str: str, alpha: int = 255) -> tuple[int, int, int, int]:
    clean = hex_str.strip().lstrip("#")
    if len(clean) != 6:
        return (59, 130, 246, alpha)
    return (int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16), alpha)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in ("seguisb.ttf", "segoeui.ttf", "arial.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


class _WinLayeredBlitter:
    """Blits a PIL RGBA image onto a Win32 WS_EX_LAYERED HWND with per-pixel alpha."""

    GWL_EXSTYLE = -20
    WS_EX_LAYERED = 0x00080000
    ULW_ALPHA = 0x00000002
    DIB_RGB_COLORS = 0

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class SIZE(ctypes.Structure):
        _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

    class BLENDFUNCTION(ctypes.Structure):
        _fields_ = [
            ("BlendOp", ctypes.c_ubyte),
            ("BlendFlags", ctypes.c_ubyte),
            ("SourceConstantAlpha", ctypes.c_ubyte),
            ("AlphaFormat", ctypes.c_ubyte),
        ]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    def __init__(self, root: tk.Tk) -> None:
        self.user32 = ctypes.windll.user32
        self.gdi32 = ctypes.windll.gdi32
        root.update_idletasks()
        raw_hwnd = int(root.winfo_id())
        self.hwnd = self.user32.GetAncestor(raw_hwnd, 2) or raw_hwnd
        style = self.user32.GetWindowLongW(self.hwnd, self.GWL_EXSTYLE)
        self.user32.SetWindowLongW(self.hwnd, self.GWL_EXSTYLE, style | self.WS_EX_LAYERED)

    def blit(self, img: Image.Image, win_x: int, win_y: int) -> None:
        w, h = img.size
        if img.mode != "RGBA":
            img = img.convert("RGBA")

        # Premultiply alpha & convert RGBA -> BGRA for GDI UpdateLayeredWindow
        r, g, b, a = img.split()
        raw_bgra = Image.merge("RGBA", (b, g, r, a)).tobytes()
        buf = bytearray(raw_bgra)
        for i in range(0, len(buf), 4):
            alpha = buf[i + 3]
            if alpha == 0:
                buf[i] = 0
                buf[i + 1] = 0
                buf[i + 2] = 0
            elif alpha < 255:
                buf[i] = (buf[i] * alpha) // 255
                buf[i + 1] = (buf[i + 1] * alpha) // 255
                buf[i + 2] = (buf[i + 2] * alpha) // 255

        screen_dc = self.user32.GetDC(0)
        mem_dc = self.gdi32.CreateCompatibleDC(screen_dc)

        bmi = self.BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(self.BITMAPINFOHEADER)
        bmi.biWidth = w
        bmi.biHeight = -h  # top-down DIB
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0

        bits_ptr = ctypes.c_void_p()
        hbmp = self.gdi32.CreateDIBSection(
            mem_dc, ctypes.byref(bmi), self.DIB_RGB_COLORS, ctypes.byref(bits_ptr), None, 0
        )
        if not hbmp:
            self.gdi32.DeleteDC(mem_dc)
            self.user32.ReleaseDC(0, screen_dc)
            return

        ctypes.memmove(bits_ptr, bytes(buf), len(buf))
        old_bmp = self.gdi32.SelectObject(mem_dc, hbmp)

        dst_pt = self.POINT(int(win_x), int(win_y))
        src_pt = self.POINT(0, 0)
        size = self.SIZE(w, h)
        blend = self.BLENDFUNCTION(0, 0, 255, 1)

        self.user32.UpdateLayeredWindow(
            self.hwnd,
            screen_dc,
            ctypes.byref(dst_pt),
            ctypes.byref(size),
            mem_dc,
            ctypes.byref(src_pt),
            0,
            ctypes.byref(blend),
            self.ULW_ALPHA,
        )

        self.gdi32.SelectObject(mem_dc, old_bmp)
        self.gdi32.DeleteObject(hbmp)
        self.gdi32.DeleteDC(mem_dc)
        self.user32.ReleaseDC(0, screen_dc)


class FloatingDesktopPet:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.pid_path = data_dir / "desktop_pet.pid"
        self.pid_path.write_text(str(os.getpid()), encoding="utf-8")

        self.state: dict[str, Any] = load_state(data_dir)
        self.last_status = str(self.state.get("statusText") or "")
        self.bubble_until = time.time() + 4.5

        self.root = tk.Tk()
        self.root.title("Agy Desktop Pet")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)

        self.use_layered = sys.platform == "win32"
        self.blitter: _WinLayeredBlitter | None = None
        if self.use_layered:
            self.root.configure(bg="black")
            self.blitter = _WinLayeredBlitter(self.root)
        else:
            self.root.configure(bg=CHROMA)
            self.canvas = tk.Canvas(self.root, bg=CHROMA, highlightthickness=0)
            self.canvas.pack(fill="both", expand=True)

        self.win_w = 260
        self.win_h = 250
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.x = max(20, sw - self.win_w - 36)
        self.y = max(20, sh - self.win_h - 68)
        self.root.geometry(f"{self.win_w}x{self.win_h}+{self.x}+{self.y}")

        self.roam_dir = -1
        self.boop_bounce = 0.0
        self.drag_moved = False
        self.drag_start_x = 0
        self.drag_start_y = 0
        self.particles: list[dict[str, Any]] = []
        self.last_poll = 0.0
        self.last_particle_spawn = 0.0
        self.t0 = time.perf_counter()

        # Context menu
        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="🐾 Boop (+5 XP)", command=self.boop)
        self.menu.add_separator()
        for label, skin_id in (
            ("🐱 Cyber-Cat", "cyber-cat"),
            ("🤖 ROG Bot", "rog-bot"),
            ("🐉 Pixel Dragon", "pixel-dragon"),
            ("✨ Agy Mascot", "agy-orb"),
        ):
            self.menu.add_command(label=label, command=lambda s=skin_id: self.set_pref(skin=s))
        self.menu.add_separator()
        for label, beh in (
            ("🔄 Auto (Sync + Auto-Sleep)", "auto"),
            ("🚶 Walk / Roam", "roam"),
            ("💤 Sleep", "sleep"),
            ("🎉 Party", "party"),
            ("😌 Chill Idle", "idle"),
        ):
            self.menu.add_command(label=label, command=lambda b=beh: self.set_behavior(b))
        self.menu.add_separator()
        self.menu.add_command(label="📏 Size: Small (0.8x)", command=lambda: self.set_pref(size=0.8))
        self.menu.add_command(label="📏 Size: Normal (1.0x)", command=lambda: self.set_pref(size=1.0))
        self.menu.add_command(label="📏 Size: Large (1.4x)", command=lambda: self.set_pref(size=1.4))
        self.menu.add_separator()
        self.menu.add_command(label="✖ Close Desktop Pet", command=self.close)

        target = self.root if self.use_layered else self.canvas
        target.bind("<ButtonPress-1>", self._on_press)
        target.bind("<B1-Motion>", self._on_drag)
        target.bind("<ButtonRelease-1>", self._on_release)
        target.bind("<Button-3>", self._on_right_click)
        target.bind("<Double-Button-1>", lambda _e: self.set_behavior("roam" if not self.state.get("roam") else "auto"))

        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._tick()

    def set_pref(self, skin: str | None = None, size: float | None = None) -> None:
        s = load_state(self.data_dir)
        if skin:
            s["skin"] = skin
        if size is not None:
            s["size"] = size
        s["lastAgentActivityAt"] = time.time()
        self.state = save_state(s, self.data_dir)

    def set_behavior(self, beh: str) -> None:
        mapping = {
            "auto": ("happy", "Back to live Agy sync!", False),
            "roam": ("working", "Exploring the screen!", True),
            "sleep": ("sleepy", "Zzz... Nap time!", False),
            "party": ("party", "Party time!!", True),
            "idle": ("idle", "Chilling right here...", False),
        }
        mood, speech, roam = mapping.get(beh, ("idle", "Ready!", False))
        s = load_state(self.data_dir)
        s["behavior"] = beh
        s["roam"] = roam
        s["mood"] = mood
        s["statusText"] = speech
        if beh != "sleep":
            s["lastAgentActivityAt"] = time.time()
        append_history(s, "Desktop State", speech, s["rgb"]["hex"])
        self.state = save_state(s, self.data_dir)
        self.last_status = speech
        self.bubble_until = time.time() + 3.5

    def boop(self) -> None:
        self.boop_bounce = 1.0
        for _ in range(6):
            self.particles.append(
                {
                    "x": self.win_w / 2 + random.uniform(-24, 24),
                    "y": self.win_h * 0.62 + random.uniform(-14, 6),
                    "vx": random.uniform(-0.8, 0.8),
                    "vy": random.uniform(-2.4, -1.2),
                    "life": 1.0,
                    "kind": "heart",
                }
            )
        s = load_state(self.data_dir)
        s["petCount"] = int(s.get("petCount", 0)) + 1
        s["xp"] = int(s.get("xp", 0)) + 5
        s["mood"] = "happy"
        s["lastAgentActivityAt"] = time.time()
        skin = str(s.get("skin") or "cyber-cat")
        s["statusText"] = pick_boop_line(skin)
        append_history(s, "Desktop Boop", s["statusText"], s["rgb"]["hex"])
        self.state = save_state(s, self.data_dir)
        self.last_status = self.state["statusText"]
        self.bubble_until = time.time() + 3.8

    def _on_press(self, event: tk.Event) -> None:
        self.drag_moved = False
        self.drag_start_x = event.x
        self.drag_start_y = event.y

    def _on_drag(self, event: tk.Event) -> None:
        dx = event.x - self.drag_start_x
        dy = event.y - self.drag_start_y
        if abs(dx) > 3 or abs(dy) > 3:
            self.drag_moved = True
        self.x += dx
        self.y += dy
        self.root.geometry(f"+{self.x}+{self.y}")

    def _on_release(self, _event: tk.Event) -> None:
        if not self.drag_moved:
            self.boop()

    def _on_right_click(self, event: tk.Event) -> None:
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def close(self) -> None:
        try:
            self.pid_path.unlink(missing_ok=True)
        except OSError:
            pass
        self.root.destroy()

    def _render_rgba_frame(self, t: float, accent_hex: str, mood: str, skin: str, scale: float) -> Image.Image:
        # Dynamic window dimensions so large pets + speech bubble never overlap or clip
        target_w = max(250, int(190 * scale) + 80)
        target_h = max(230, int(165 * scale) + 100)
        if target_w != self.win_w or target_h != self.win_h:
            dw = target_w - self.win_w
            dh = target_h - self.win_h
            self.x -= dw // 2
            self.y -= dh
            self.win_w = target_w
            self.win_h = target_h
            self.root.geometry(f"{self.win_w}x{self.win_h}+{self.x}+{self.y}")

        ss = 2  # 2x supersampling for crisp anti-aliased curves
        W, H = self.win_w * ss, self.win_h * ss
        glow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        fg_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow_layer)
        d = ImageDraw.Draw(fg_layer)

        accent = _hex_to_rgba(accent_hex, 255)
        accent_glow = _hex_to_rgba(accent_hex, 145)
        eye_col = (239, 68, 68, 255) if mood == "error" else accent

        cx = W / 2
        foot_offset = 60 if skin == "rog-bot" else (46 if skin == "pixel-dragon" else (44 if skin == "agy-orb" else 54))
        head_offset = 56 if skin == "rog-bot" else (48 if skin in ("cyber-cat", "pixel-dragon") else 38)
        cy = H - (foot_offset * scale * ss) - 24

        bob = math.sin(t * (2.0 if mood == "sleepy" else 4.0)) * 4.0 * ss
        jump = self.boop_bounce * -16.0 * ss
        shake = (math.sin(t * 42.0) * 4.0 * ss) if mood == "error" else 0.0
        px = cx + shake
        py = cy + bob + jump
        k = scale * ss

        def sx(dx: float) -> float:
            return px + dx * k

        def sy(dy: float) -> float:
            return py + dy * k

        # Soft ground shadow anchored directly beneath the scaled pet
        sh_y = cy + foot_offset * k
        sh_b = max(0.72, 1.0 - self.boop_bounce * 0.24)
        sh_rx = 44 * k * sh_b
        sh_ry = 9 * k * sh_b
        gd.ellipse(
            [cx - sh_rx, sh_y - sh_ry, cx + sh_rx, sh_y + sh_ry],
            fill=_hex_to_rgba(accent_hex, int(90 * sh_b)),
        )
        d.ellipse(
            [cx - sh_rx * 0.85, sh_y - sh_ry * 0.8, cx + sh_rx * 0.85, sh_y + sh_ry * 0.8],
            fill=(10, 14, 24, int(115 * sh_b)),
        )

        lw = max(2, int(round(3.0 * k)))

        if skin == "agy-orb":
            # Tilted orbital ring
            gd.ellipse([sx(-44), sy(-11), sx(44), sy(18)], outline=accent_glow, width=lw + 2)
            d.ellipse([sx(-44), sy(-11), sx(44), sy(18)], outline=accent, width=lw)

            # Floating hands
            hy = math.sin(t * 20) * 6 if mood == "working" else math.sin(t * 3) * 3
            for hx, h_dy in ((-34, 10 + hy), (34, 10 - hy)):
                d.ellipse([sx(hx - 7), sy(h_dy - 7), sx(hx + 7), sy(h_dy + 7)], fill=(30, 41, 59, 255), outline=accent, width=max(2, int(2.4 * k)))

            # Core sphere
            gd.ellipse([sx(-30), sy(-34), sx(30), sy(26)], outline=accent_glow, width=lw + 4)
            d.ellipse([sx(-30), sy(-34), sx(30), sy(26)], fill=(15, 23, 42, 255), outline=accent, width=lw)

            # Eyes
            if mood == "sleepy":
                d.line([sx(-16), sy(-6), sx(-6), sy(-6)], fill=eye_col, width=lw)
                d.line([sx(6), sy(-6), sx(16), sy(-6)], fill=eye_col, width=lw)
            elif mood in ("happy", "celebrating", "party"):
                d.arc([sx(-16), sy(-11), sx(-6), sy(1)], start=180, end=360, fill=eye_col, width=lw)
                d.arc([sx(6), sy(-11), sx(16), sy(1)], start=180, end=360, fill=eye_col, width=lw)
            else:
                lx = math.sin(t * 3) * 3 if mood == "thinking" else 0
                gd.ellipse([sx(-15 + lx), sy(-13), sx(-5 + lx), sy(1)], fill=eye_col)
                gd.ellipse([sx(5 + lx), sy(-13), sx(15 + lx), sy(1)], fill=eye_col)
                d.ellipse([sx(-14.5 + lx), sy(-12.5), sx(-5.5 + lx), sy(0.5)], fill=eye_col)
                d.ellipse([sx(5.5 + lx), sy(-12.5), sx(14.5 + lx), sy(0.5)], fill=eye_col)

        elif skin == "rog-bot":
            fh = 12 + math.sin(t * 28) * 5
            gd.polygon([(sx(-16), sy(40)), (sx(-10), sy(40 + fh)), (sx(-3), sy(40))], fill=accent_glow)
            gd.polygon([(sx(3), sy(40)), (sx(10), sy(40 + fh)), (sx(16), sy(40))], fill=accent_glow)
            d.polygon([(sx(-16), sy(40)), (sx(-10), sy(40 + fh)), (sx(-3), sy(40))], fill=accent)
            d.polygon([(sx(3), sy(40)), (sx(10), sy(40 + fh)), (sx(16), sy(40))], fill=accent)

            ant = math.sin(t * 10) * 6 if mood == "thinking" else 0
            d.line([sx(0), sy(-36), sx(ant), sy(-52)], fill=accent, width=lw)
            gd.ellipse([sx(ant - 5), sy(-57), sx(ant + 5), sy(-47)], fill=eye_col)
            d.ellipse([sx(ant - 4.5), sy(-56.5), sx(ant + 4.5), sy(-47.5)], fill=eye_col)

            poly = [
                (sx(-36), sy(-24)), (sx(-22), sy(-36)), (sx(22), sy(-36)), (sx(36), sy(-24)),
                (sx(32), sy(20)), (sx(18), sy(40)), (sx(-18), sy(40)), (sx(-32), sy(20)),
            ]
            gd.polygon(poly, outline=accent_glow, width=lw + 3)
            d.polygon(poly, fill=(17, 21, 33, 255), outline=accent, width=lw)
            d.polygon([(sx(-26), sy(-16)), (sx(26), sy(-16)), (sx(22), sy(6)), (sx(-22), sy(6))], fill=(6, 8, 15, 255))
            scan = math.sin(t * 5) * 7 if mood == "thinking" else 0
            gd.rounded_rectangle([sx(-14 + scan), sy(-9), sx(14 + scan), sy(-2)], radius=3 * k, fill=eye_col)
            d.rounded_rectangle([sx(-14 + scan), sy(-9), sx(14 + scan), sy(-2)], radius=3 * k, fill=eye_col)
            d.line([sx(-14), sy(18), sx(0), sy(28), sx(14), sy(18)], fill=accent, width=lw)

        elif skin == "pixel-dragon":
            flap = math.sin(t * (14 if mood in ("working", "celebrating") else 6)) * 12
            w_col = _hex_to_rgba(accent_hex, 125)
            d.polygon([(sx(-18), sy(-4)), (sx(-56), sy(-24 + flap)), (sx(-42), sy(14 + flap * 0.4))], fill=w_col, outline=accent, width=max(2, int(2 * k)))
            d.polygon([(sx(18), sy(-4)), (sx(56), sy(-24 + flap)), (sx(42), sy(14 + flap * 0.4))], fill=w_col, outline=accent, width=max(2, int(2 * k)))
            d.rounded_rectangle([sx(-24), sy(6), sx(24), sy(40)], radius=12 * k, fill=(22, 27, 46, 255), outline=accent, width=lw)
            d.polygon([(sx(-22), sy(-26)), (sx(-32), sy(-48)), (sx(-10), sy(-32))], fill=accent)
            d.polygon([(sx(22), sy(-26)), (sx(32), sy(-48)), (sx(10), sy(-32))], fill=accent)
            gd.rounded_rectangle([sx(-30), sy(-32), sx(30), sy(10)], radius=14 * k, outline=accent_glow, width=lw + 3)
            d.rounded_rectangle([sx(-30), sy(-32), sx(30), sy(10)], radius=14 * k, fill=(31, 40, 69, 255), outline=accent, width=lw)
            if mood == "sleepy":
                d.line([sx(-18), sy(-13), sx(-8), sy(-13)], fill=eye_col, width=lw)
                d.line([sx(8), sy(-13), sx(18), sy(-13)], fill=eye_col, width=lw)
            else:
                gd.ellipse([sx(-18), sy(-18), sx(-8), sy(-8)], fill=eye_col)
                gd.ellipse([sx(8), sy(-18), sx(18), sy(-8)], fill=eye_col)
                d.ellipse([sx(-18), sy(-18), sx(-8), sy(-8)], fill=eye_col)
                d.ellipse([sx(8), sy(-18), sx(18), sy(-8)], fill=eye_col)

        else:
            # Cyber-Cat
            wag = math.sin(t * (9 if mood in ("happy", "celebrating", "party") else 3.2)) * 16
            d.line([sx(26), sy(34), sx(56 + wag), sy(16), sx(52 + wag), sy(-8)], fill=accent, width=max(3, int(6 * k)), joint="curve")
            d.rounded_rectangle([sx(-28), sy(12), sx(28), sy(50)], radius=14 * k, fill=(22, 28, 46, 255), outline=accent, width=lw)
            d.rounded_rectangle([sx(-18), sy(14), sx(18), sy(20)], radius=3 * k, fill=accent)
            ear_t = -4 if math.sin(t * 2.7) > 0.94 else 0
            d.polygon([(sx(-30), sy(-14)), (sx(-36), sy(-46 + ear_t)), (sx(-10), sy(-28))], fill=(17, 22, 38, 255), outline=accent, width=lw)
            d.polygon([(sx(30), sy(-14)), (sx(36), sy(-46)), (sx(10), sy(-28))], fill=(17, 22, 38, 255), outline=accent, width=lw)
            gd.rounded_rectangle([sx(-36), sy(-34), sx(36), sy(18)], radius=20 * k, outline=accent_glow, width=lw + 3)
            d.rounded_rectangle([sx(-36), sy(-34), sx(36), sy(18)], radius=20 * k, fill=(27, 35, 59, 255), outline=accent, width=lw)
            d.rounded_rectangle([sx(-27), sy(-20), sx(27), sy(2)], radius=10 * k, fill=(7, 11, 20, 255))
            if mood == "sleepy":
                d.line([sx(-19), sy(-9), sx(-9), sy(-9)], fill=eye_col, width=lw)
                d.line([sx(9), sy(-9), sx(19), sy(-9)], fill=eye_col, width=lw)
            elif mood in ("happy", "celebrating", "party"):
                d.arc([sx(-19), sy(-14), sx(-9), sy(-2)], start=180, end=360, fill=eye_col, width=lw)
                d.arc([sx(9), sy(-14), sx(19), sy(-2)], start=180, end=360, fill=eye_col, width=lw)
            else:
                lx = math.sin(t * 3) * 3 if mood == "thinking" else 0
                gd.ellipse([sx(-19 + lx), sy(-14), sx(-9 + lx), sy(-4)], fill=eye_col)
                gd.ellipse([sx(9 + lx), sy(-14), sx(19 + lx), sy(-4)], fill=eye_col)
                d.ellipse([sx(-19 + lx), sy(-14), sx(-9 + lx), sy(-4)], fill=eye_col)
                d.ellipse([sx(9 + lx), sy(-14), sx(19 + lx), sy(-4)], fill=eye_col)
            # Paws
            ply = math.sin(t * 24) * 5 if mood == "working" else 0
            pry = math.cos(t * 24) * 5 if mood == "working" else 0
            d.rounded_rectangle([sx(-24), sy(34 + ply), sx(-8), sy(46 + ply)], radius=5 * k, fill=(36, 47, 77, 255), outline=accent, width=max(2, int(2 * k)))
            d.rounded_rectangle([sx(8), sy(34 + pry), sx(24), sy(46 + pry)], radius=5 * k, fill=(36, 47, 77, 255), outline=accent, width=max(2, int(2 * k)))

        # Particles (hearts, zzz, confetti)
        p_font = _load_font(max(18, int(11 * ss)))
        for p in list(self.particles):
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["life"] -= 0.03
            if p["life"] <= 0:
                self.particles.remove(p)
                continue
            alpha = int(max(0, min(255, p["life"] * 255)))
            px_p, py_p = p["x"] * ss, p["y"] * ss
            if p["kind"] == "heart":
                d.text((px_p, py_p), "♥", fill=(255, 42, 109, alpha), font=p_font, anchor="mm")
            elif p["kind"] == "zzz":
                d.text((px_p, py_p), "Z", fill=(148, 163, 184, alpha), font=p_font, anchor="mm")
            else:
                sz = 4 * ss
                d.rectangle([px_p - sz, py_p - sz, px_p + sz, py_p + sz], fill=(*p["col"], alpha))

        # Dynamic Speech Bubble positioned cleanly ABOVE the scaled head
        if time.time() < self.bubble_until and self.last_status:
            font_sz = max(20, int(10.5 * ss * min(1.25, max(0.9, scale))))
            b_font = _load_font(font_sz)
            label = self.last_status[:34] + ("..." if len(self.last_status) > 34 else "")
            bbox = d.textbbox((0, 0), label, font=b_font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            pad_x, pad_y = 14 * ss, 8 * ss
            bw = min(W - 16 * ss, tw + pad_x * 2)
            bh = th + pad_y * 2
            head_top = py - head_offset * k
            b_bottom = max(bh + 6 * ss, head_top - 14 * ss)
            b_top = b_bottom - bh
            b_left = max(8 * ss, cx - bw / 2)
            b_right = min(W - 8 * ss, cx + bw / 2)
            gd.rounded_rectangle([b_left, b_top, b_right, b_bottom], radius=10 * ss, outline=accent_glow, width=4)
            d.rounded_rectangle([b_left, b_top, b_right, b_bottom], radius=10 * ss, fill=(12, 16, 28, 235), outline=accent, width=max(2, int(2 * ss)))
            d.text((cx, (b_top + b_bottom) / 2), label, fill=(248, 250, 252, 255), font=b_font, anchor="mm")

        # Blur glow layer and composite foreground cleanly
        glow_blurred = glow_layer.filter(ImageFilter.GaussianBlur(radius=4 * ss))
        composed = Image.alpha_composite(glow_blurred, fg_layer)
        return composed.resize((self.win_w, self.win_h), Image.Resampling.LANCZOS)

    def _tick(self) -> None:
        now = time.time()
        if now - self.last_poll > 0.25:
            self.last_poll = now
            self.state = load_state(self.data_dir)
            new_status = str(self.state.get("statusText") or "")
            if new_status != self.last_status:
                self.last_status = new_status
                self.bubble_until = now + 4.5

        mood = str(self.state.get("mood") or "idle")
        behavior = str(self.state.get("behavior") or "auto")
        scale = max(0.6, min(1.8, float(self.state.get("size") or 1.0)))
        accent = str((self.state.get("rgb") or {}).get("hex") or "#3B82F6")
        skin = str(self.state.get("skin") or "cyber-cat")

        # Ambient particles
        if now - self.last_particle_spawn > 0.55:
            self.last_particle_spawn = now
            if mood == "sleepy":
                self.particles.append({"x": self.win_w / 2 + 24 * scale, "y": self.win_h * 0.45, "vx": 0.35, "vy": -1.1, "life": 1.0, "kind": "zzz"})
            elif mood in ("celebrating", "party"):
                palette = [(255, 42, 109), (6, 182, 212), (168, 85, 247), (16, 185, 129), (245, 158, 11)]
                self.particles.append({"x": self.win_w / 2 + random.uniform(-32, 32), "y": self.win_h * 0.4, "vx": random.uniform(-1.5, 1.5), "vy": random.uniform(-2.0, 0.5), "life": 1.0, "kind": "confetti", "col": random.choice(palette)})

        # Roam autonomously when user enables Walk/Roam OR while Agy is actively working/celebrating
        should_roam = bool(self.state.get("roam")) or behavior in ("roam", "party") or (behavior == "auto" and mood in ("working", "celebrating"))
        if should_roam:
            sw = self.root.winfo_screenwidth()
            step = 2 if mood == "working" else 3
            self.x += self.roam_dir * step
            if self.x <= 12:
                self.roam_dir = 1
            elif self.x >= sw - self.win_w - 12:
                self.roam_dir = -1

        self.boop_bounce = max(0.0, self.boop_bounce * 0.85)
        t = time.perf_counter() - self.t0

        frame = self._render_rgba_frame(t, accent, mood, skin, scale)
        if self.use_layered and self.blitter is not None:
            self.blitter.blit(frame, self.x, self.y)
        else:
            self.root.geometry(f"{self.win_w}x{self.win_h}+{self.x}+{self.y}")
            self._tk_photo = ImageTk.PhotoImage(frame)
            self.canvas.delete("all")
            self.canvas.create_image(0, 0, anchor="nw", image=self._tk_photo)

        self.root.after(33, self._tick)

    def run(self) -> None:
        try:
            self.root.mainloop()
        finally:
            try:
                self.pid_path.unlink(missing_ok=True)
            except OSError:
                pass


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default=None)
    args = parser.parse_args()
    data_dir = resolve_data_dir(args.data_dir)
    FloatingDesktopPet(data_dir).run()


if __name__ == "__main__":
    main()
