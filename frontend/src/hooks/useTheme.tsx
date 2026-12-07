import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

export type ThemeMode = "light" | "dark" | "system";
const KEY = "smartscan.theme";
const mq = () => window.matchMedia("(prefers-color-scheme: dark)");

function readStored(): ThemeMode {
  try { const v = localStorage.getItem(KEY); if (v === "light" || v === "dark" || v === "system") return v; } catch {}
  return "system";
}
export function applyTheme(mode: ThemeMode) {
  const dark = mode === "dark" || (mode === "system" && mq().matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}

const Ctx = createContext<{ mode: ThemeMode; setMode: (m: ThemeMode) => void } | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [mode, setModeState] = useState<ThemeMode>(readStored);
  useEffect(() => {
    applyTheme(mode);
    if (mode !== "system") return;
    const m = mq(), on = () => applyTheme("system");
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, [mode]);
  const setMode = (m: ThemeMode) => { try { localStorage.setItem(KEY, m); } catch {} setModeState(m); };
  return <Ctx.Provider value={{ mode, setMode }}>{children}</Ctx.Provider>;
}
export function useTheme() {
  const c = useContext(Ctx); if (!c) throw new Error("useTheme outside ThemeProvider"); return c;
}
