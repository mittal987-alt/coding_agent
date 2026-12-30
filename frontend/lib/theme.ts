export type ThemeMode = "dark" | "light";

export interface ColorThemePreset {
  id: string;
  name: string;
  accent: string;
  hover: string;
}

export const COLOR_THEME_PRESETS: ColorThemePreset[] = [
  { id: "indigo", name: "Electric Indigo", accent: "#6366f1", hover: "#818cf8" },
  { id: "blue", name: "Ocean Blue", accent: "#3b82f6", hover: "#60a5fa" },
  { id: "emerald", name: "Emerald", accent: "#10b981", hover: "#34d399" },
  { id: "violet", name: "Royal Violet", accent: "#8b5cf6", hover: "#a78bfa" },
  { id: "rose", name: "Crimson Rose", accent: "#f43f5e", hover: "#fb7185" },
  { id: "amber", name: "Amber Gold", accent: "#f59e0b", hover: "#fbbf24" },
  { id: "cyan", name: "Cyber Cyan", accent: "#06b6d4", hover: "#22d3ee" },
];

const MODE_KEY = "app_theme_mode";
const ACCENT_KEY = "app_theme_accent";

function hexToRgb(hex: string): { r: number; g: number; b: number } | null {
  const clean = hex.replace("#", "").trim();
  if (!/^[0-9a-fA-F]{6}$/.test(clean)) return null;
  return {
    r: parseInt(clean.slice(0, 2), 16),
    g: parseInt(clean.slice(2, 4), 16),
    b: parseInt(clean.slice(4, 6), 16),
  };
}

function lightenHex(hex: string, amount = 0.18): string {
  const rgb = hexToRgb(hex);
  if (!rgb) return "#818cf8";
  const r = Math.min(255, Math.round(rgb.r + (255 - rgb.r) * amount));
  const g = Math.min(255, Math.round(rgb.g + (255 - rgb.g) * amount));
  const b = Math.min(255, Math.round(rgb.b + (255 - rgb.b) * amount));
  return `#${r.toString(16).padStart(2, "0")}${g.toString(16).padStart(2, "0")}${b.toString(16).padStart(2, "0")}`;
}

export function getSavedTheme(): { mode: ThemeMode; accent: string } {
  if (typeof window === "undefined") {
    return { mode: "dark", accent: "#6366f1" };
  }
  const mode = localStorage.getItem(MODE_KEY) === "light" ? "light" : "dark";
  const accent = localStorage.getItem(ACCENT_KEY) || "#6366f1";
  return { mode, accent };
}

export function applyColorTheme(mode: ThemeMode, accentHex: string): void {
  if (typeof window === "undefined") return;

  const root = document.documentElement;
  if (mode === "dark") {
    root.classList.add("dark");
  } else {
    root.classList.remove("dark");
  }

  const preset = COLOR_THEME_PRESETS.find(
    (p) => p.accent.toLowerCase() === accentHex.toLowerCase()
  );
  const hover = preset ? preset.hover : lightenHex(accentHex);
  const rgb = hexToRgb(accentHex) ?? { r: 99, g: 102, b: 241 };

  root.style.setProperty("--accent-color", accentHex);
  root.style.setProperty("--accent-hover", hover);
  root.style.setProperty("--accent-subtle", `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, 0.14)`);

  localStorage.setItem(MODE_KEY, mode);
  localStorage.setItem(ACCENT_KEY, accentHex);
  window.dispatchEvent(new CustomEvent("app-theme-changed", { detail: { mode, accent: accentHex } }));
}

export function getTerminalTheme(mode: ThemeMode, accentHex: string) {
  const rgb = hexToRgb(accentHex) ?? { r: 99, g: 102, b: 241 };
  if (mode === "light") {
    return {
      background: "#f8f8fc",
      foreground: "#1e1e2e",
      cursor: accentHex,
      cursorAccent: "#ffffff",
      selectionBackground: `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, 0.25)`,
      black: "#1e1e2e",
      red: "#dc2626",
      green: "#16a34a",
      yellow: "#ca8a04",
      blue: "#2563eb",
      magenta: "#9333ea",
      cyan: "#0891b2",
      white: "#4b5563",
      brightBlack: "#6b7280",
      brightRed: "#ef4444",
      brightGreen: "#22c55e",
      brightYellow: "#eab308",
      brightBlue: "#3b82f6",
      brightMagenta: "#a855f7",
      brightCyan: "#06b6d4",
      brightWhite: "#111827",
    };
  }

  return {
    background: "#111111",
    foreground: "#d4d4d4",
    cursor: accentHex,
    cursorAccent: "#111111",
    selectionBackground: `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, 0.30)`,
    black: "#1e1e1e",
    red: "#f44747",
    green: "#6a9955",
    yellow: "#d7ba7d",
    blue: "#569cd6",
    magenta: "#c586c0",
    cyan: "#4ec9b0",
    white: "#d4d4d4",
    brightBlack: "#808080",
    brightRed: "#f44747",
    brightGreen: "#b5cea8",
    brightYellow: "#dcdcaa",
    brightBlue: "#9cdcfe",
    brightMagenta: "#c586c0",
    brightCyan: "#4ec9b0",
    brightWhite: "#ffffff",
  };
}
