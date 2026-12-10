"""Floating, transparent, always-on-top desktop pet synced live with Agy Companion state.json."""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
import time
import tkinter as tk
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from state_store import append_history, load_state, resolve_data_dir, save_state  # noqa: E402

CHROMA = "#010203"


class FloatingDesktopPet:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.pid_path = data_dir / "desktop_pet.pid"
        self.pid_path.write_text(str(os.getpid()), encoding="utf-8")

        self.state: dict[str, Any] = load_state(data_dir)
        self.last_status = str(self.state.get("statusText") or "")
        self.bubble_until = time.time() + 4.0

        self.root = tk.Tk()
        self.root.title("Agy Desktop Pet")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=CHROMA)
        if sys.platform == "win32":
            self.root.attributes("-transparentcolor", CHROMA)

        self.win_w = 240
        self.win_h = 230
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.x = max(20, sw - self.win_w - 36)
        self.y = max(20, sh - self.win_h - 68)
        self.root.geometry(f"{self.win_w}x{self.win_h}+{self.x}+{self.y}")

        self.canvas = tk.Canvas(
            self.root,
            width=self.win_w,
            height=self.win_h,
            bg=CHROMA,
            highlightthickness=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self.roam = False
        self.roam_dir = -1
        self.boop_bounce = 0.0
        self.drag_moved = False
        self.drag_start_x = 0
        self.drag_start_y = 0
        self.hearts: list[dict[str, float]] = []
        self.last_poll = 0.0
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
        self.menu.add_command(label="🚶 Toggle Roam", command=self.toggle_roam)
        self.menu.add_command(label="📏 Size: Small (0.8x)", command=lambda: self.set_pref(size=0.8))
        self.menu.add_command(label="📏 Size: Normal (1.0x)", command=lambda: self.set_pref(size=1.0))
        self.menu.add_command(label="📏 Size: Large (1.4x)", command=lambda: self.set_pref(size=1.4))
        self.menu.add_separator()
        self.menu.add_command(label="✖ Close Desktop Pet", command=self.close)

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<Double-Button-1>", lambda _e: self.toggle_roam())

        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._tick()

    def set_pref(self, skin: str | None = None, size: float | None = None) -> None:
        s = load_state(self.data_dir)
        if skin:
            s["skin"] = skin
        if size is not None:
            s["size"] = size
        self.state = save_state(s, self.data_dir)

    def toggle_roam(self) -> None:
        self.roam = not self.roam
        self.last_status = "Roaming mode ON!" if self.roam else "Perched in place."
        self.bubble_until = time.time() + 2.5

    def boop(self) -> None:
        self.boop_bounce = 1.0
        for _ in range(5):
            self.hearts.append(
                {
                    "x": self.win_w / 2 + random.uniform(-22, 22),
                    "y": self.win_h * 0.56 + random.uniform(-10, 10),
                    "vy": random.uniform(-2.2, -1.2),
                    "life": 1.0,
                }
            )
        s = load_state(self.data_dir)
        s["petCount"] = int(s.get("petCount", 0)) + 1
        s["xp"] = int(s.get("xp", 0)) + 5
        s["mood"] = "happy"
        s["statusText"] = f"Purr~ (+5 XP! Petted {s['petCount']}x)"
        append_history(s, "Desktop Boop", s["statusText"], s["rgb"]["hex"])
        self.state = save_state(s, self.data_dir)
        self.last_status = self.state["statusText"]
        self.bubble_until = time.time() + 3.0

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

    def _draw_pet(self, t: float, accent: str, mood: str, skin: str, scale: float) -> None:
        cx = self.win_w / 2
        cy = self.win_h * 0.62
        bob = math.sin(t * (2.0 if mood == "sleepy" else 4.0)) * 4.0
        jump = self.boop_bounce * -16.0
        shake = math.sin(t * 40.0) * 4.0 if mood == "error" else 0.0
        px = cx + shake
        py = cy + bob + jump

        def sx(dx: float) -> float:
            return px + dx * scale

        def sy(dy: float) -> float:
            return py + dy * scale

        # Shadow anchored below pet
        foot = 52 if skin == "rog-bot" else 46
        sh_y = cy + foot * scale
        sh_scale = max(0.7, 1.0 - self.boop_bounce * 0.25)
        self.canvas.create_oval(
            cx - 38 * scale * sh_scale,
            sh_y - 7 * scale * sh_scale,
            cx + 38 * scale * sh_scale,
            sh_y + 7 * scale * sh_scale,
            fill="#141926",
            outline=accent,
            width=1,
        )

        if skin == "agy-orb":
            # Floating Antigravity AI Orb Mascot
            ring_r = 42 * scale
            self.canvas.create_oval(
                px - ring_r,
                py - ring_r * 0.35,
                px + ring_r,
                py + ring_r * 0.35,
                outline=accent,
                width=max(2, int(2.5 * scale)),
            )
            r = 28 * scale
            self.canvas.create_oval(px - r, py - r, px + r, py + r, fill="#111827", outline=accent, width=3)
            # Glowing eyes
            eye_col = "#EF4444" if mood == "error" else accent
            self.canvas.create_oval(sx(-12), sy(-8), sx(-4), sy(2), fill=eye_col, outline="")
            self.canvas.create_oval(sx(4), sy(-8), sx(12), sy(2), fill=eye_col, outline="")
            # Cute floating hands
            hand_y = math.sin(t * 14) * 5 if mood == "working" else 0
            self.canvas.create_oval(sx(-34), sy(6 + hand_y), sx(-24), sy(16 + hand_y), fill="#1F2937", outline=accent, width=2)
            self.canvas.create_oval(sx(24), sy(6 - hand_y), sx(34), sy(16 - hand_y), fill="#1F2937", outline=accent, width=2)
        elif skin == "rog-bot":
            # Thrust flames
            fh = 12 + math.sin(t * 28) * 5
            self.canvas.create_polygon(sx(-14), sy(36), sx(-8), sy(36 + fh), sx(-2), sy(36), fill=accent)
            self.canvas.create_polygon(sx(2), sy(36), sx(8), sy(36 + fh), sx(14), sy(36), fill=accent)
            # Antenna
            self.canvas.create_line(sx(0), sy(-34), sx(0), sy(-50), fill=accent, width=3)
            self.canvas.create_oval(sx(-4), sy(-54), sx(4), sy(-46), fill=accent, outline="")
            # Chassis
            self.canvas.create_polygon(
                sx(-32), sy(-20), sx(-18), sy(-34), sx(18), sy(-34), sx(32), sy(-20),
                sx(28), sy(22), sx(14), sy(36), sx(-14), sy(36), sx(-28), sy(22),
                fill="#111521", outline=accent, width=3,
            )
            # Visor
            self.canvas.create_rectangle(sx(-22), sy(-14), sx(22), sy(4), fill="#06080F", outline="")
            eye_col = "#EF4444" if mood == "error" else accent
            scan = math.sin(t * 5) * 6 if mood == "thinking" else 0
            self.canvas.create_rectangle(sx(-12 + scan), sy(-8), sx(12 + scan), sy(-2), fill=eye_col, outline="")
        elif skin == "pixel-dragon":
            flap = math.sin(t * (14 if mood in ("working", "celebrating") else 6)) * 10
            self.canvas.create_polygon(sx(-16), sy(-2), sx(-50), sy(-20 + flap), sx(-36), sy(12), fill="#1E293B", outline=accent, width=2)
            self.canvas.create_polygon(sx(16), sy(-2), sx(50), sy(-20 + flap), sx(36), sy(12), fill="#1E293B", outline=accent, width=2)
            self.canvas.create_rectangle(sx(-22), sy(4), sx(22), sy(36), fill="#161B2E", outline=accent, width=3)
            self.canvas.create_polygon(sx(-20), sy(-24), sx(-28), sy(-44), sx(-8), sy(-28), fill=accent)
            self.canvas.create_polygon(sx(20), sy(-24), sx(28), sy(-44), sx(8), sy(-28), fill=accent)
            self.canvas.create_rectangle(sx(-28), sy(-30), sx(28), sy(10), fill="#1F2845", outline=accent, width=3)
            eye_col = "#EF4444" if mood == "error" else accent
            self.canvas.create_oval(sx(-16), sy(-18), sx(-6), sy(-8), fill=eye_col, outline="")
            self.canvas.create_oval(sx(6), sy(-18), sx(16), sy(-8), fill=eye_col, outline="")
        else:
            # Cyber-Cat
            wag = math.sin(t * (8 if mood in ("happy", "celebrating") else 3)) * 14
            self.canvas.create_line(sx(24), sy(30), sx(52 + wag), sy(16), sx(48 + wag), sy(-8), smooth=True, fill=accent, width=6, capstyle="round")
            self.canvas.create_rectangle(sx(-24), sy(10), sx(24), sy(44), fill="#161C2E", outline=accent, width=3)
            self.canvas.create_polygon(sx(-28), sy(-14), sx(-32), sy(-44), sx(-8), sy(-26), fill="#111626", outline=accent, width=3)
            self.canvas.create_polygon(sx(28), sy(-14), sx(32), sy(-44), sx(8), sy(-26), fill="#111626", outline=accent, width=3)
            self.canvas.create_rectangle(sx(-32), sy(-32), sx(32), sy(14), fill="#1B233B", outline=accent, width=3)
            self.canvas.create_rectangle(sx(-24), sy(-18), sx(24), sy(2), fill="#070B14", outline="")
            eye_col = "#EF4444" if mood == "error" else accent
            if mood == "sleepy":
                self.canvas.create_line(sx(-17), sy(-8), sx(-7), sy(-8), fill=eye_col, width=3)
                self.canvas.create_line(sx(7), sy(-8), sx(17), sy(-8), fill=eye_col, width=3)
            else:
                self.canvas.create_oval(sx(-17), sy(-13), sx(-7), sy(-3), fill=eye_col, outline="")
                self.canvas.create_oval(sx(7), sy(-13), sx(17), sy(-3), fill=eye_col, outline="")

        # Hearts / boop particles
        for h in list(self.hearts):
            h["y"] += h["vy"]
            h["life"] -= 0.035
            if h["life"] <= 0:
                self.hearts.remove(h)
            else:
                self.canvas.create_text(h["x"], h["y"], text="♥", fill="#FF2A6D", font=("Segoe UI", 12, "bold"))

        # Mini speech bubble when fresh event arrives
        if time.time() < self.bubble_until and self.last_status:
            label = self.last_status[:34] + ("..." if len(self.last_status) > 34 else "")
            self.canvas.create_rectangle(14, 8, self.win_w - 14, 34, fill="#0F172A", outline=accent, width=2)
            self.canvas.create_text(self.win_w / 2, 21, text=label, fill="#F8FAFC", font=("Segoe UI", 8, "bold"))

    def _tick(self) -> None:
        now = time.time()
        if now - self.last_poll > 0.25:
            self.last_poll = now
            self.state = load_state(self.data_dir)
            new_status = str(self.state.get("statusText") or "")
            if new_status != self.last_status:
                self.last_status = new_status
                self.bubble_until = now + 4.0

        if self.roam:
            sw = self.root.winfo_screenwidth()
            self.x += self.roam_dir * 2
            if self.x <= 10:
                self.roam_dir = 1
            elif self.x >= sw - self.win_w - 10:
                self.roam_dir = -1
            self.root.geometry(f"+{self.x}+{self.y}")

        self.boop_bounce = max(0.0, self.boop_bounce * 0.85)
        self.canvas.delete("all")

        t = time.perf_counter() - self.t0
        accent = str((self.state.get("rgb") or {}).get("hex") or "#3B82F6")
        mood = str(self.state.get("mood") or "idle")
        skin = str(self.state.get("skin") or "cyber-cat")
        scale = max(0.6, min(1.5, float(self.state.get("size") or 1.0)))
        self._draw_pet(t, accent, mood, skin, scale)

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
