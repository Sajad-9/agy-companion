import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";

type Skin = "cyber-cat" | "rog-bot" | "pixel-dragon" | "agy-orb";
type Effect = "solid" | "pulse" | "wave" | "rainbow";

interface HistoryItem {
  ts: string;
  event: string;
  label: string;
  hex: string;
}

interface CompanionState {
  skin: Skin;
  size: number;
  mood: string;
  behavior?: string;
  roam?: boolean;
  statusText: string;
  lastTool: string;
  lastEvent: string;
  xp: number;
  level: number;
  toolCount: number;
  sessionCount: number;
  errorCount: number;
  petCount: number;
  soundEnabled: boolean;
  desktopPetRunning?: boolean;
  rgb: {
    mode: "auto" | "manual";
    hex: string;
    effect: Effect;
    brightness: number;
    preset: string;
  };
  hardware: {
    backend: string;
    connected: boolean;
    devices: string[];
    lastError: string;
  };
  history: HistoryItem[];
}

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
  maxLife: number;
  color: string;
  kind: "spark" | "heart" | "confetti" | "zzz" | "orb";
  size: number;
}

interface KeyCell {
  el: HTMLDivElement;
  row: number;
  col: number;
  flashUntil: number;
  pressedUntil: number;
}

const KEY_LAYOUT: Array<Array<{ label: string; flex?: number }>> = [
  [
    { label: "ESC" }, { label: "1" }, { label: "2" }, { label: "3" }, { label: "4" },
    { label: "5" }, { label: "6" }, { label: "7" }, { label: "8" }, { label: "9" },
    { label: "0" }, { label: "BS", flex: 1.5 },
  ],
  [
    { label: "TAB", flex: 1.3 }, { label: "Q" }, { label: "W" }, { label: "E" }, { label: "R" },
    { label: "T" }, { label: "Y" }, { label: "U" }, { label: "I" }, { label: "O" },
    { label: "P" }, { label: "\\", flex: 1.2 },
  ],
  [
    { label: "CAPS", flex: 1.5 }, { label: "A" }, { label: "S" }, { label: "D" }, { label: "F" },
    { label: "G" }, { label: "H" }, { label: "J" }, { label: "K" }, { label: "L" },
    { label: "ENT", flex: 1.8 },
  ],
  [
    { label: "SHFT", flex: 1.9 }, { label: "Z" }, { label: "X" }, { label: "C" }, { label: "V" },
    { label: "B" }, { label: "N" }, { label: "M" }, { label: "," }, { label: "." },
    { label: "UP" }, { label: "/", flex: 1.1 },
  ],
  [
    { label: "CTRL", flex: 1.2 }, { label: "ROG", flex: 1.2 }, { label: "ALT", flex: 1.2 },
    { label: "SPACE", flex: 4.5 }, { label: "FN", flex: 1.1 },
    { label: "◀" }, { label: "▼" }, { label: "▶" },
  ],
];

let state: CompanionState = {
  skin: "cyber-cat",
  size: 1.0,
  mood: "idle",
  statusText: "Ready to code together!",
  lastTool: "",
  lastEvent: "init",
  xp: 0,
  level: 1,
  toolCount: 0,
  sessionCount: 0,
  errorCount: 0,
  petCount: 0,
  soundEnabled: true,
  rgb: { mode: "auto", hex: "#3B82F6", effect: "pulse", brightness: 100, preset: "auto" },
  hardware: { backend: "virtual", connected: false, devices: [], lastError: "" },
  history: [],
};

const particles: Particle[] = [];
const keyCells: KeyCell[] = [];
let rippleOrigin: { row: number; col: number; start: number } | null = null;
let boopBounce = 0;
let petWalkX = 0;
let petWalkDir = 1;
let lastFrameTs = 0;
let lastSpawnTs = 0;
let lastTypeTs = 0;
let audioCtx: AudioContext | null = null;

// DOM refs
const moodDot = document.getElementById("mood-dot")!;
const levelBadge = document.getElementById("level-badge")!;
const xpFill = document.getElementById("xp-fill")!;
const xpText = document.getElementById("xp-text")!;
const soundBtn = document.getElementById("sound-btn")!;
const floatBtn = document.getElementById("float-btn")!;
const miniBtn = document.getElementById("mini-btn")!;
const shellEl = document.getElementById("app")!;
const hwPill = document.getElementById("hw-pill")!;
const moodChip = document.getElementById("mood-chip")!;
const speechBubble = document.getElementById("speech-bubble")!;
const canvas = document.getElementById("pet-canvas") as HTMLCanvasElement;
const ctx = canvas.getContext("2d")!;
const sizeSlider = document.getElementById("size-slider") as HTMLInputElement;
const sizeReadout = document.getElementById("size-readout")!;
const talkForm = document.getElementById("talk-form") as HTMLFormElement;
const talkInput = document.getElementById("talk-input") as HTMLInputElement;
const hexTag = document.getElementById("hex-tag")!;
const autoSyncToggle = document.getElementById("auto-sync-toggle") as HTMLInputElement;
const colorPicker = document.getElementById("color-picker") as HTMLInputElement;
const brightSlider = document.getElementById("bright-slider") as HTMLInputElement;
const brightReadout = document.getElementById("bright-readout")!;
const kbdGrid = document.getElementById("kbd-grid")!;
const statTools = document.getElementById("stat-tools")!;
const statSessions = document.getElementById("stat-sessions")!;
const statBoops = document.getElementById("stat-boops")!;
const statErrors = document.getElementById("stat-errors")!;
const hwDrawer = document.getElementById("hw-drawer") as HTMLDetailsElement;
const hwStatusDetail = document.getElementById("hw-status-detail")!;
const testRgbBtn = document.getElementById("test-rgb-btn")!;
const eventFeed = document.getElementById("event-feed")!;

function playSynth(kind: "boop" | "click" | "celebrate") {
  if (!state.soundEnabled) return;
  try {
    if (!audioCtx) {
      audioCtx = new (window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext)();
    }
    const now = audioCtx.currentTime;
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.connect(gain);
    gain.connect(audioCtx.destination);
    if (kind === "boop") {
      osc.type = "triangle";
      osc.frequency.setValueAtTime(520, now);
      osc.frequency.exponentialRampToValueAtTime(880, now + 0.11);
      gain.gain.setValueAtTime(0.08, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.14);
      osc.start(now);
      osc.stop(now + 0.15);
    } else if (kind === "click") {
      osc.type = "sine";
      osc.frequency.setValueAtTime(680, now);
      gain.gain.setValueAtTime(0.04, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.05);
      osc.start(now);
      osc.stop(now + 0.06);
    } else {
      osc.type = "triangle";
      osc.frequency.setValueAtTime(523, now);
      osc.frequency.setValueAtTime(659, now + 0.08);
      osc.frequency.setValueAtTime(784, now + 0.16);
      gain.gain.setValueAtTime(0.08, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.3);
      osc.start(now);
      osc.stop(now + 0.31);
    }
  } catch {
    // Ignore audio context autoplay errors
  }
}

function hexToRgbTuple(hex: string): [number, number, number] {
  const clean = hex.replace("#", "");
  if (clean.length !== 6) return [59, 130, 246];
  return [
    parseInt(clean.slice(0, 2), 16),
    parseInt(clean.slice(2, 4), 16),
    parseInt(clean.slice(4, 6), 16),
  ];
}

function hslToRgb(h: number, s: number, l: number): [number, number, number] {
  const c = (1 - Math.abs(2 * l - 1)) * s;
  const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
  const m = l - c / 2;
  let r = 0, g = 0, b = 0;
  if (h < 60) [r, g, b] = [c, x, 0];
  else if (h < 120) [r, g, b] = [x, c, 0];
  else if (h < 180) [r, g, b] = [0, c, x];
  else if (h < 240) [r, g, b] = [0, x, c];
  else if (h < 300) [r, g, b] = [x, 0, c];
  else [r, g, b] = [c, 0, x];
  return [Math.round((r + m) * 255), Math.round((g + m) * 255), Math.round((b + m) * 255)];
}

function buildKeyboard() {
  kbdGrid.innerHTML = "";
  keyCells.length = 0;
  KEY_LAYOUT.forEach((rowItems, rowIdx) => {
    const rowEl = document.createElement("div");
    rowEl.className = "kbd-row";
    rowItems.forEach((keyDef, colIdx) => {
      const cap = document.createElement("div");
      cap.className = "keycap";
      cap.style.flex = String(keyDef.flex ?? 1);
      cap.textContent = keyDef.label;
      const cell: KeyCell = { el: cap, row: rowIdx, col: colIdx, flashUntil: 0, pressedUntil: 0 };
      cap.addEventListener("click", () => {
        const now = performance.now();
        cell.pressedUntil = now + 160;
        cell.flashUntil = now + 350;
        rippleOrigin = { row: rowIdx, col: colIdx, start: now };
        playSynth("click");
      });
      rowEl.appendChild(cap);
      keyCells.push(cell);
    });
    kbdGrid.appendChild(rowEl);
  });
}

function spawnParticles(kind: Particle["kind"], count: number, color: string, originX?: number, originY?: number) {
  const rect = canvas.getBoundingClientRect();
  const cx = originX ?? rect.width / 2;
  const cy = originY ?? rect.height / 2;
  const palette = ["#FF2A6D", "#06B6D4", "#A855F7", "#10B981", "#F59E0B"];
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2;
    const speed = kind === "zzz" ? 0.4 + Math.random() * 0.4 : 1.1 + Math.random() * 2.4;
    particles.push({
      x: cx + (Math.random() - 0.5) * 32,
      y: cy + (Math.random() - 0.5) * 20,
      vx: kind === "zzz" ? 0.25 : Math.cos(angle) * speed,
      vy: kind === "zzz" || kind === "heart" ? -1.0 - Math.random() * 1.2 : Math.sin(angle) * speed - 0.8,
      life: 1.0,
      maxLife: kind === "zzz" ? 90 : 45 + Math.random() * 25,
      color: kind === "confetti" ? palette[i % palette.length] : color,
      kind,
      size: kind === "confetti" ? 4 + Math.random() * 3 : 3 + Math.random() * 3,
    });
  }
}

function drawRoundedRect(x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
}

function drawCyberCat(t: number, accent: string, mood: string) {
  const bob = mood === "sleepy" ? Math.sin(t * 2) * 2 : Math.sin(t * 4) * 4;
  const bounce = boopBounce * -14;
  const shake = mood === "error" ? Math.sin(t * 42) * 4 : 0;
  ctx.save();
  ctx.translate(shake, bob + bounce);

  // Tail swish
  const tailWag = Math.sin(t * (mood === "celebrating" || mood === "happy" ? 9 : 3.2)) * 18;
  ctx.strokeStyle = accent;
  ctx.lineWidth = 7;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.moveTo(28, 36);
  ctx.quadraticCurveTo(64 + tailWag, 24, 58 + tailWag, -8);
  ctx.stroke();

  // Body
  ctx.fillStyle = "#161C2E";
  ctx.strokeStyle = accent;
  ctx.lineWidth = 3;
  drawRoundedRect(-28, 12, 56, 38, 16);
  ctx.fill();
  ctx.stroke();

  // Collar glow
  ctx.fillStyle = accent;
  drawRoundedRect(-18, 14, 36, 6, 3);
  ctx.fill();

  // Ears
  const earTwitch = Math.sin(t * 2.7) > 0.94 ? -4 : 0;
  ctx.fillStyle = "#111626";
  ctx.beginPath();
  ctx.moveTo(-30, -14);
  ctx.lineTo(-36, -46 + earTwitch);
  ctx.lineTo(-10, -28);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  ctx.beginPath();
  ctx.moveTo(30, -14);
  ctx.lineTo(36, -46);
  ctx.lineTo(10, -28);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  // Head
  ctx.fillStyle = "#1B233B";
  drawRoundedRect(-36, -34, 72, 52, 22);
  ctx.fill();
  ctx.stroke();

  // Visor
  ctx.fillStyle = "#070B14";
  drawRoundedRect(-27, -20, 54, 22, 10);
  ctx.fill();

  // Eyes
  const blink = mood !== "error" && Math.sin(t * 1.9) > 0.97;
  ctx.fillStyle = mood === "error" ? "#EF4444" : accent;
  ctx.strokeStyle = mood === "error" ? "#EF4444" : accent;
  ctx.shadowColor = ctx.fillStyle;
  ctx.shadowBlur = 12;

  if (mood === "sleepy" || blink) {
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(-19, -9);
    ctx.lineTo(-9, -9);
    ctx.moveTo(9, -9);
    ctx.lineTo(19, -9);
    ctx.stroke();
  } else if (mood === "error") {
    ctx.lineWidth = 2.6;
    ctx.beginPath();
    ctx.moveTo(-19, -13); ctx.lineTo(-10, -5);
    ctx.moveTo(-10, -13); ctx.lineTo(-19, -5);
    ctx.moveTo(10, -13); ctx.lineTo(19, -5);
    ctx.moveTo(19, -13); ctx.lineTo(10, -5);
    ctx.stroke();
  } else if (mood === "happy" || mood === "celebrating" || mood === "party") {
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(-14, -7, 5.5, Math.PI, 0);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(14, -7, 5.5, Math.PI, 0);
    ctx.stroke();
  } else {
    const lookX = mood === "thinking" ? Math.sin(t * 3) * 3 : 0;
    ctx.beginPath();
    ctx.arc(-14 + lookX, -9, 5, 0, Math.PI * 2);
    ctx.arc(14 + lookX, -9, 5, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.shadowBlur = 0;

  // Mouth & Whiskers
  ctx.strokeStyle = "#94A3B8";
  ctx.lineWidth = 2;
  ctx.beginPath();
  if (mood === "error") {
    ctx.arc(0, 11, 5, Math.PI, 0);
  } else {
    ctx.moveTo(-5, 7);
    ctx.quadraticCurveTo(0, 12, 5, 7);
  }
  ctx.stroke();

  // Paws (tapping rapidly when working!)
  const pawLeftY = mood === "working" ? Math.sin(t * 24) * 5 : 0;
  const pawRightY = mood === "working" ? Math.cos(t * 24) * 5 : 0;
  ctx.fillStyle = "#242F4D";
  ctx.strokeStyle = accent;
  ctx.lineWidth = 2;
  drawRoundedRect(-24, 34 + pawLeftY, 16, 12, 6);
  ctx.fill();
  ctx.stroke();
  drawRoundedRect(8, 34 + pawRightY, 16, 12, 6);
  ctx.fill();
  ctx.stroke();

  // Thinking holographic ring
  if (mood === "thinking") {
    ctx.strokeStyle = accent;
    ctx.lineWidth = 2;
    for (let i = 0; i < 3; i++) {
      const a = t * 3 + (i * Math.PI * 2) / 3;
      ctx.beginPath();
      ctx.arc(Math.cos(a) * 44, -18 + Math.sin(a) * 14, 3.5, 0, Math.PI * 2);
      ctx.fillStyle = accent;
      ctx.fill();
    }
  }
  ctx.restore();
}

function drawRogBot(t: number, accent: string, mood: string) {
  const hover = Math.sin(t * 3.6) * 5 + boopBounce * -14;
  const shake = mood === "error" ? Math.sin(t * 42) * 4 : 0;
  ctx.save();
  ctx.translate(shake, hover);

  // Thruster flames
  const flameH = 12 + Math.sin(t * 30) * 5;
  ctx.fillStyle = accent;
  ctx.beginPath();
  ctx.moveTo(-18, 40);
  ctx.lineTo(-10, 40 + flameH);
  ctx.lineTo(-2, 40);
  ctx.moveTo(2, 40);
  ctx.lineTo(10, 40 + flameH);
  ctx.lineTo(18, 40);
  ctx.fill();

  // Antenna
  const antRot = mood === "thinking" ? Math.sin(t * 10) * 8 : 0;
  ctx.strokeStyle = accent;
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(0, -36);
  ctx.lineTo(antRot, -54);
  ctx.stroke();
  ctx.fillStyle = mood === "error" ? "#EF4444" : accent;
  ctx.beginPath();
  ctx.arc(antRot, -56, 4.5, 0, Math.PI * 2);
  ctx.fill();

  // Angular ROG Head / Chassis
  ctx.fillStyle = "#111521";
  ctx.strokeStyle = accent;
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(-36, -24);
  ctx.lineTo(-22, -36);
  ctx.lineTo(22, -36);
  ctx.lineTo(36, -24);
  ctx.lineTo(32, 20);
  ctx.lineTo(18, 40);
  ctx.lineTo(-18, 40);
  ctx.lineTo(-32, 20);
  ctx.closePath();
  ctx.fill();
  ctx.stroke();

  // Cyber diagonal visor
  ctx.fillStyle = "#06080F";
  ctx.beginPath();
  ctx.moveTo(-26, -16);
  ctx.lineTo(26, -16);
  ctx.lineTo(22, 6);
  ctx.lineTo(-22, 6);
  ctx.closePath();
  ctx.fill();

  // Glowing LED eye bar
  const scanX = mood === "thinking" ? Math.sin(t * 5) * 14 : 0;
  ctx.fillStyle = mood === "error" ? "#EF4444" : accent;
  ctx.shadowColor = ctx.fillStyle;
  ctx.shadowBlur = 14;
  drawRoundedRect(-14 + scanX * 0.5, -9, 28, 7, 3.5);
  ctx.fill();
  ctx.shadowBlur = 0;

  // Chest ROG slash accent
  ctx.strokeStyle = accent;
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(-14, 18);
  ctx.lineTo(0, 28);
  ctx.lineTo(14, 18);
  ctx.stroke();
  ctx.restore();
}

function drawPixelDragon(t: number, accent: string, mood: string) {
  const hover = Math.sin(t * 4) * 5 + boopBounce * -14;
  const wingFlap = Math.sin(t * (mood === "working" || mood === "celebrating" ? 14 : 6)) * 12;
  ctx.save();
  ctx.translate(0, hover);

  // Wings
  ctx.fillStyle = accent;
  ctx.globalAlpha = 0.35;
  ctx.beginPath();
  ctx.moveTo(-18, -4);
  ctx.lineTo(-56, -24 + wingFlap);
  ctx.lineTo(-42, 14 + wingFlap * 0.4);
  ctx.closePath();
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(18, -4);
  ctx.lineTo(56, -24 + wingFlap);
  ctx.lineTo(42, 14 + wingFlap * 0.4);
  ctx.closePath();
  ctx.fill();
  ctx.globalAlpha = 1;

  // Tail
  ctx.strokeStyle = accent;
  ctx.lineWidth = 6;
  ctx.beginPath();
  ctx.moveTo(22, 24);
  ctx.quadraticCurveTo(50, 34, 56, 10 + Math.sin(t * 5) * 8);
  ctx.stroke();

  // Body
  ctx.fillStyle = "#161B2E";
  ctx.strokeStyle = accent;
  ctx.lineWidth = 3;
  drawRoundedRect(-24, 6, 48, 34, 14);
  ctx.fill();
  ctx.stroke();

  // Horns
  ctx.fillStyle = accent;
  ctx.beginPath();
  ctx.moveTo(-22, -26);
  ctx.lineTo(-32, -48);
  ctx.lineTo(-10, -32);
  ctx.closePath();
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(22, -26);
  ctx.lineTo(32, -48);
  ctx.lineTo(10, -32);
  ctx.closePath();
  ctx.fill();

  // Snout/Head
  ctx.fillStyle = "#1F2845";
  drawRoundedRect(-30, -32, 60, 42, 15);
  ctx.fill();
  ctx.stroke();

  // Eyes
  ctx.fillStyle = mood === "error" ? "#EF4444" : accent;
  ctx.shadowColor = ctx.fillStyle;
  ctx.shadowBlur = 10;
  ctx.beginPath();
  ctx.arc(-13, -13, 5, 0, Math.PI * 2);
  ctx.arc(13, -13, 5, 0, Math.PI * 2);
  ctx.fill();
  ctx.shadowBlur = 0;

  // Nostrils
  ctx.fillStyle = "#94A3B8";
  ctx.fillRect(-7, -2, 3, 3);
  ctx.fillRect(4, -2, 3, 3);
  ctx.restore();
}

function drawAgyOrb(t: number, accent: string, mood: string) {
  const hover = Math.sin(t * 3.8) * 5 + boopBounce * -14;
  const shake = mood === "error" ? Math.sin(t * 42) * 4 : 0;
  ctx.save();
  ctx.translate(shake, hover);

  // Rotating orbital ring
  ctx.save();
  ctx.rotate(Math.sin(t * 1.4) * 0.22);
  ctx.strokeStyle = accent;
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  ctx.ellipse(0, 4, 44, 14, 0, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();

  // Floating hands
  const handY = mood === "working" ? Math.sin(t * 20) * 6 : Math.sin(t * 3) * 3;
  ctx.fillStyle = "#1E293B";
  ctx.strokeStyle = accent;
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  ctx.arc(-34, 10 + handY, 7, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(34, 10 - handY, 7, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Core Antigravity sphere
  ctx.fillStyle = "#0F172A";
  ctx.strokeStyle = accent;
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.arc(0, -4, 30, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Expressive eyes
  const eyeColor = mood === "error" ? "#EF4444" : accent;
  ctx.fillStyle = eyeColor;
  ctx.strokeStyle = eyeColor;
  ctx.shadowColor = eyeColor;
  ctx.shadowBlur = 12;
  if (mood === "sleepy") {
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(-16, -6); ctx.lineTo(-6, -6);
    ctx.moveTo(6, -6); ctx.lineTo(16, -6);
    ctx.stroke();
  } else if (mood === "happy" || mood === "celebrating" || mood === "party") {
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(-11, -4, 5, Math.PI, 0);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(11, -4, 5, Math.PI, 0);
    ctx.stroke();
  } else {
    const lookX = mood === "thinking" ? Math.sin(t * 3) * 3 : 0;
    ctx.beginPath();
    ctx.ellipse(-10 + lookX, -6, 4.5, 6.5, 0, 0, Math.PI * 2);
    ctx.ellipse(10 + lookX, -6, 4.5, 6.5, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.shadowBlur = 0;

  if (mood === "thinking") {
    for (let i = 0; i < 3; i++) {
      const a = t * 3.5 + (i * Math.PI * 2) / 3;
      ctx.beginPath();
      ctx.arc(Math.cos(a) * 44, -22 + Math.sin(a) * 10, 3, 0, Math.PI * 2);
      ctx.fillStyle = accent;
      ctx.fill();
    }
  }
  ctx.restore();
}

function renderLoop(now: number) {
  const t = now / 1000;
  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  if (rect.width > 0 && rect.height > 0) {
    const w = Math.floor(rect.width * dpr);
    const h = Math.floor(rect.height * dpr);
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, rect.width, rect.height);

    const accent = state.rgb.hex || "#3B82F6";
    const dt = lastFrameTs ? Math.min(0.05, (now - lastFrameTs) / 1000) : 0.016;
    lastFrameTs = now;

    // Autonomous movement across the stage when active/roaming
    const shouldMove =
      state.behavior === "roam" ||
      state.roam ||
      state.mood === "working" ||
      state.mood === "party" ||
      state.mood === "celebrating";
    const maxWalk = Math.max(0, rect.width / 2 - 64 * state.size);
    if (shouldMove && maxWalk > 8) {
      const speed = state.mood === "party" ? 72 : state.mood === "working" ? 48 : 34;
      petWalkX += petWalkDir * speed * dt;
      if (petWalkX > maxWalk) {
        petWalkX = maxWalk;
        petWalkDir = -1;
      } else if (petWalkX < -maxWalk) {
        petWalkX = -maxWalk;
        petWalkDir = 1;
      }
    } else if (state.mood === "sleepy" || state.mood === "idle") {
      petWalkX *= 0.96;
    }

    const petX = rect.width / 2 + petWalkX;
    const centerY = rect.height * 0.5;
    const footOffset =
      state.skin === "rog-bot" ? 60 : state.skin === "pixel-dragon" ? 46 : state.skin === "agy-orb" ? 44 : 54;
    const shadowY = Math.min(rect.height - 8, centerY + footOffset * state.size);
    const shadowBounce = Math.max(0.72, 1 - boopBounce * 0.24);

    // Ground glow shadow anchored directly beneath the scaled pet
    ctx.save();
    ctx.fillStyle = accent;
    ctx.globalAlpha = 0.2 * shadowBounce;
    ctx.beginPath();
    ctx.ellipse(
      petX,
      shadowY,
      44 * state.size * shadowBounce,
      9 * state.size * shadowBounce,
      0,
      0,
      Math.PI * 2,
    );
    ctx.fill();
    ctx.restore();

    // Auto ambient particles by mood
    if (now - lastSpawnTs > 380) {
      lastSpawnTs = now;
      if (state.mood === "working") {
        spawnParticles("spark", 2, accent, petX, centerY + 10 * state.size);
      } else if (state.mood === "celebrating" || state.mood === "party") {
        spawnParticles("confetti", 4, accent, petX, centerY - 24 * state.size);
      } else if (state.mood === "sleepy") {
        spawnParticles("zzz", 1, "#94A3B8", petX + 26 * state.size, centerY - 28 * state.size);
      }
    }

    // Pet typing animation on virtual keyboard while agent works
    if (state.mood === "working" && now - lastTypeTs > 130 && keyCells.length > 0) {
      lastTypeTs = now;
      const cell = keyCells[Math.floor(Math.random() * keyCells.length)];
      cell.pressedUntil = now + 110;
      cell.flashUntil = now + 220;
    }

    boopBounce = Math.max(0, boopBounce * 0.88);

    // Draw scaled Pet with subtle lean while walking
    const lean = shouldMove && maxWalk > 8 ? petWalkDir * 0.06 : 0;
    ctx.save();
    ctx.translate(petX, centerY);
    ctx.rotate(lean);
    ctx.scale(state.size, state.size);
    if (state.skin === "rog-bot") drawRogBot(t, accent, state.mood);
    else if (state.skin === "pixel-dragon") drawPixelDragon(t, accent, state.mood);
    else if (state.skin === "agy-orb") drawAgyOrb(t, accent, state.mood);
    else drawCyberCat(t, accent, state.mood);
    ctx.restore();

    // Update & draw particles
    for (let i = particles.length - 1; i >= 0; i--) {
      const p = particles[i];
      p.x += p.vx;
      p.y += p.vy;
      p.life -= 1 / p.maxLife;
      if (p.life <= 0) {
        particles.splice(i, 1);
        continue;
      }
      ctx.save();
      ctx.globalAlpha = Math.max(0, p.life);
      ctx.fillStyle = p.color;
      if (p.kind === "heart") {
        ctx.font = `${Math.round(p.size * 2.5)}px sans-serif`;
        ctx.fillText("♥", p.x, p.y);
      } else if (p.kind === "zzz") {
        ctx.font = "bold 12px sans-serif";
        ctx.fillText("Z", p.x, p.y);
      } else {
        ctx.fillRect(p.x, p.y, p.size, p.size);
      }
      ctx.restore();
    }
  }

  // Update 60fps Virtual RGB Keyboard glow
  const [br, bg, bb] = hexToRgbTuple(state.rgb.hex);
  const brightScale = Math.max(0.1, (state.rgb.brightness ?? 100) / 100);
  const effect = state.rgb.effect || "pulse";
  for (const cell of keyCells) {
    let r = br, g = bg, b = bb;
    let intensity = 0.68;

    if (effect === "rainbow") {
      const hue = ((cell.col * 24 + cell.row * 18) - t * 140) % 360;
      [r, g, b] = hslToRgb((hue + 360) % 360, 0.95, 0.55);
      intensity = 0.78;
    } else if (effect === "wave") {
      const wave = 0.4 + 0.6 * (0.5 + 0.5 * Math.sin(t * 4.5 - cell.col * 0.55 - cell.row * 0.35));
      intensity = wave;
    } else if (effect === "pulse") {
      intensity = 0.42 + 0.52 * (0.5 + 0.5 * Math.sin(t * 2.8));
    }

    if (rippleOrigin) {
      const age = (now - rippleOrigin.start) / 1000;
      if (age < 0.7) {
        const dist = Math.hypot(cell.row - rippleOrigin.row, cell.col - rippleOrigin.col);
        if (Math.abs(dist - age * 14) < 1.3) {
          intensity = 1.0;
          r = 255; g = 255; b = 255;
        }
      } else {
        rippleOrigin = null;
      }
    }

    if (now < cell.flashUntil) {
      intensity = 1.0;
    }
    cell.el.classList.toggle("pressed", now < cell.pressedUntil);

    const alpha = Math.min(1, intensity * brightScale);
    cell.el.style.borderColor = `rgba(${r}, ${g}, ${b}, ${(0.25 + alpha * 0.7).toFixed(2)})`;
    cell.el.style.boxShadow = `0 0 ${Math.round(8 * alpha)}px rgba(${r}, ${g}, ${b}, ${(alpha * 0.55).toFixed(2)}), inset 0 0 6px rgba(${r}, ${g}, ${b}, ${(alpha * 0.25).toFixed(2)})`;
  }

  requestAnimationFrame(renderLoop);
}

function applyState(next: CompanionState | undefined) {
  if (!next || typeof next !== "object") return;
  const prevMood = state.mood;
  state = { ...state, ...next, rgb: { ...state.rgb, ...(next.rgb || {}) }, hardware: { ...state.hardware, ...(next.hardware || {}) } };

  const accent = state.rgb.hex || "#3B82F6";
  document.documentElement.style.setProperty("--accent-neon", accent);

  const xpIntoLevel = state.xp % 100;
  levelBadge.textContent = `Lv.${state.level}`;
  xpFill.style.width = `${xpIntoLevel}%`;
  xpText.textContent = `${xpIntoLevel} / 100 XP`;
  soundBtn.textContent = state.soundEnabled ? "🔊" : "🔇";
  const floatingOn = Boolean(state.desktopPetRunning);
  floatBtn.textContent = floatingOn ? "🐾 Floating ON" : "🐾 Pop Out";
  floatBtn.classList.toggle("active", floatingOn);

  moodChip.textContent = (state.mood || "idle").toUpperCase();
  speechBubble.textContent = state.statusText || "Ready!";
  speechBubble.title = state.statusText || "";

  if (prevMood !== state.mood && (state.mood === "celebrating" || state.mood === "party")) {
    const rect = canvas.getBoundingClientRect();
    spawnParticles("confetti", 18, accent, rect.width / 2, rect.height * 0.45);
    playSynth("celebrate");
  }

  sizeSlider.value = String(state.size ?? 1.0);
  sizeReadout.textContent = `${Number(state.size ?? 1.0).toFixed(2).replace(/\.00$/, ".0")}x`;
  hexTag.textContent = accent.toUpperCase();
  colorPicker.value = accent;
  autoSyncToggle.checked = state.rgb.mode === "auto";
  brightSlider.value = String(state.rgb.brightness ?? 100);
  brightReadout.textContent = `${state.rgb.brightness ?? 100}%`;

  document.querySelectorAll<HTMLButtonElement>("#skin-pills .pill").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.skin === state.skin);
  });
  document.querySelectorAll<HTMLButtonElement>("#behavior-pills .pill").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.behavior === (state.behavior || "auto"));
  });
  document.querySelectorAll<HTMLButtonElement>("#effect-pills .pill").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.effect === state.rgb.effect);
  });

  statTools.textContent = String(state.toolCount ?? 0);
  statSessions.textContent = String(state.sessionCount ?? 0);
  statBoops.textContent = String(state.petCount ?? 0);
  statErrors.textContent = String(state.errorCount ?? 0);

  const hw = state.hardware;
  if (hw?.connected) {
    hwPill.textContent = `${hw.backend.toUpperCase()} Live`;
    hwPill.classList.add("connected");
    hwStatusDetail.textContent = `Connected (${hw.backend}): ${hw.devices.join(", ")}`;
  } else {
    hwPill.textContent = "Virtual RGB";
    hwPill.classList.remove("connected");
    hwStatusDetail.textContent = hw?.lastError
      ? `Virtual mode (${hw.lastError})`
      : "Virtual mode active. Start OpenRGB SDK (:6742) or ASUS Aura to sync real hardware.";
  }

  eventFeed.innerHTML = "";
  (state.history || []).forEach((item) => {
    const li = document.createElement("li");
    const dot = document.createElement("span");
    dot.className = "feed-dot";
    dot.style.background = item.hex || accent;
    const ts = document.createElement("span");
    ts.className = "mono";
    ts.textContent = item.ts;
    const msg = document.createElement("span");
    msg.className = "feed-msg";
    msg.textContent = `[${item.event}] ${item.label}`;
    li.append(dot, ts, msg);
    eventFeed.appendChild(li);
  });
}

const app = new App({ name: "Agy Companion", version: "1.0.0" }, {});

async function callAppTool(name: string, args: Record<string, unknown> = {}) {
  try {
    const res = await app.callServerTool({ name, arguments: args });
    if (res?.structuredContent) {
      applyState(res.structuredContent as unknown as CompanionState);
    }
  } catch {
    // Silent fallback when previewing standalone
  }
}

// Register handlers BEFORE connect()
app.ontoolinput = () => {
  moodChip.textContent = "SYNCING";
};
app.ontoolresult = (result) => {
  if (result?.structuredContent) {
    applyState(result.structuredContent as unknown as CompanionState);
  }
};
app.onhostcontextchanged = (hostCtx) => {
  if (hostCtx.theme) applyDocumentTheme(hostCtx.theme);
  if (hostCtx.styles?.variables) applyHostStyleVariables(hostCtx.styles.variables);
};

// Wire interactive controls
canvas.addEventListener("click", (e) => {
  const rect = canvas.getBoundingClientRect();
  boopBounce = 1.0;
  spawnParticles("heart", 7, "#FF2A6D", e.clientX - rect.left, e.clientY - rect.top);
  playSynth("boop");
  void callAppTool("app_pet_boop");
});

document.querySelectorAll<HTMLButtonElement>("#skin-pills .pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    playSynth("click");
    void callAppTool("app_update_prefs", { skin: btn.dataset.skin });
  });
});

document.querySelectorAll<HTMLButtonElement>("#behavior-pills .pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    playSynth("click");
    void callAppTool("app_set_behavior", { behavior: btn.dataset.behavior });
  });
});

talkForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = talkInput.value.trim();
  if (!text) return;
  talkInput.value = "";
  boopBounce = 0.85;
  playSynth("boop");
  void callAppTool("app_talk_to_pet", { message: text });
});

sizeSlider.addEventListener("input", () => {
  const val = parseFloat(sizeSlider.value);
  state.size = val;
  sizeReadout.textContent = `${val.toFixed(2).replace(/\.00$/, ".0")}x`;
});
sizeSlider.addEventListener("change", () => {
  void callAppTool("app_update_prefs", { size: parseFloat(sizeSlider.value) });
});

autoSyncToggle.addEventListener("change", () => {
  playSynth("click");
  void callAppTool("app_update_prefs", { rgb_mode: autoSyncToggle.checked ? "auto" : "manual" });
});

document.querySelectorAll<HTMLButtonElement>("#preset-row .swatch").forEach((btn) => {
  btn.addEventListener("click", () => {
    playSynth("click");
    void callAppTool("app_update_prefs", { manual_hex: btn.dataset.hex, rgb_mode: "manual" });
  });
});

colorPicker.addEventListener("change", () => {
  void callAppTool("app_update_prefs", { manual_hex: colorPicker.value, rgb_mode: "manual" });
});

document.querySelectorAll<HTMLButtonElement>("#effect-pills .pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    playSynth("click");
    void callAppTool("app_update_prefs", { effect: btn.dataset.effect });
  });
});

brightSlider.addEventListener("change", () => {
  void callAppTool("app_update_prefs", { brightness: parseInt(brightSlider.value, 10) });
});

soundBtn.addEventListener("click", () => {
  void callAppTool("app_update_prefs", { sound_enabled: !state.soundEnabled });
});

floatBtn.addEventListener("click", () => {
  playSynth("celebrate");
  void callAppTool("app_toggle_desktop_pet");
});

miniBtn.addEventListener("click", () => {
  playSynth("click");
  const isMini = shellEl.classList.toggle("mini-mode");
  miniBtn.classList.toggle("active", isMini);
});

hwPill.addEventListener("click", () => {
  hwDrawer.open = !hwDrawer.open;
});

testRgbBtn.addEventListener("click", () => {
  playSynth("celebrate");
  void callAppTool("app_test_rgb", { hex_color: state.rgb.hex || "#FF0028" });
});

buildKeyboard();
requestAnimationFrame(renderLoop);

async function boot() {
  try {
    await app.connect();
    const hostCtx = app.getHostContext();
    if (hostCtx?.theme) applyDocumentTheme(hostCtx.theme);
    if (hostCtx?.styles?.variables) applyHostStyleVariables(hostCtx.styles.variables);

    await callAppTool("app_get_state");
    setInterval(() => {
      void callAppTool("app_get_state");
    }, 850);
  } catch {
    // Allow standalone preview outside MCP host
  }
}

void boot();
