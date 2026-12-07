import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, CircleHelp, X, Copy, FileArchive, FileText, FolderMinus, History as HistoryIcon, Info, LayoutDashboard, Menu, Monitor, Moon, PanelLeftClose, PanelLeftOpen, ScanLine, Settings, Sun, Trash2 } from "lucide-react";
import { api } from "../services/api";
import { useTheme, type ThemeMode } from "../hooks/useTheme";
import { ErrorBoundary } from "../components/ErrorBoundary";
import { BrandLogo } from "../components/BrandLogo";
import { useIsDesktop } from "../hooks/useMediaQuery";

export const APP_VERSION = "0.1.0";
const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard }, { to: "/scan", label: "Scan Files", icon: ScanLine },
  { to: "/duplicates", label: "Duplicates", icon: Copy }, { to: "/large-files", label: "Large Files", icon: FileArchive },
  { to: "/junk-files", label: "Junk Files", icon: Trash2 }, { to: "/empty-folders", label: "Empty Folders", icon: FolderMinus }, { to: "/similar", label: "Similar Documents", icon: FileText },
  { to: "/analytics", label: "Analytics", icon: BarChart3 }, { to: "/history", label: "History", icon: HistoryIcon },
  { to: "/settings", label: "Settings", icon: Settings }, { to: "/help", label: "Help", icon: CircleHelp },
  { to: "/about", label: "About", icon: Info },
];
const THEMES: { mode: ThemeMode; label: string; icon: typeof Sun }[] = [
  { mode: "light", label: "Light", icon: Sun }, { mode: "system", label: "System", icon: Monitor }, { mode: "dark", label: "Dark", icon: Moon },
];

export default function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const { pathname } = useLocation();
  const { mode, setMode } = useTheme();
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 15000, retry: false });
  useEffect(() => setMobileOpen(false), [pathname]);
  // Drawer: Escape closes it, and the page behind it does not scroll while it is open.
  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setMobileOpen(false); };
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => { document.body.style.overflow = prev; window.removeEventListener("keydown", onKey); };
  }, [mobileOpen]);
  // Leaving the drawer layout (rotating a tablet, resizing a window) must not leave it open.
  useEffect(() => {
    const m = window.matchMedia("(min-width: 1024px)");
    const on = () => { if (m.matches) setMobileOpen(false); };
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  const title = NAV.find((n) => n.to === pathname)?.label ?? "ARS Scan Detector";
  const online = health.isSuccess;
  const desktop = useIsDesktop();

  return (
    <div className="flex min-h-dvh">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-card focus:p-2">Skip to content</a>
      <aside aria-label="Primary" inert={!mobileOpen && !desktop ? true : undefined} className={`fixed inset-y-0 left-0 z-40 flex h-dvh w-[min(18rem,85vw)] flex-col bg-[var(--sidebar-bg)] pl-[env(safe-area-inset-left)] text-[var(--sidebar-text)] transition-transform lg:sticky lg:top-0 lg:z-auto lg:translate-x-0 lg:pl-0 ${mobileOpen ? "translate-x-0" : "-translate-x-full"} ${collapsed ? "lg:w-16" : "lg:w-60"}`}>
        <div className="flex h-14 shrink-0 items-center gap-2 px-4 pt-[env(safe-area-inset-top)] text-lg font-semibold text-white">
          <BrandLogo size={28} className="shrink-0" />
          <span className={`flex-1 truncate ${collapsed ? "lg:sr-only" : ""}`}>ARS Scan Detector</span>
          <button type="button" className="-mr-2 rounded p-2 hover:bg-[var(--sidebar-active-bg)] lg:hidden" aria-label="Close navigation" onClick={() => setMobileOpen(false)}><X className="h-5 w-5" /></button>
        </div>
        <nav className="flex-1 space-y-1 overflow-y-auto overscroll-contain px-2 pb-2" aria-label="Main navigation">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end title={collapsed ? label : undefined}
              className={({ isActive }) => `flex min-h-11 items-center gap-3 rounded-md border-l-2 px-3 py-2 text-sm transition-colors lg:min-h-0 ${isActive ? "border-brand bg-[var(--sidebar-active-bg)] text-white" : "border-transparent hover:bg-[var(--sidebar-active-bg)]"}`}>
              <Icon className="h-4 w-4 shrink-0" aria-hidden />
              <span className={collapsed ? "lg:sr-only" : ""}>{label}</span>
            </NavLink>
          ))}
        </nav>
        <button onClick={() => setCollapsed((c) => !c)} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} className="m-2 hidden items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-[var(--sidebar-active-bg)] lg:flex">
          {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          <span className={collapsed ? "sr-only" : ""}>Collapse</span>
        </button>
      </aside>
      {mobileOpen && <div className="fixed inset-0 z-30 bg-black/50 lg:hidden" onClick={() => setMobileOpen(false)} aria-hidden />}
      <div className="flex min-w-0 flex-1 flex-col pr-[env(safe-area-inset-right)]">
        <header className="sticky top-0 z-20 flex min-h-14 items-center gap-2 border-b border-border bg-card px-3 pt-[env(safe-area-inset-top)] sm:gap-3 sm:px-4 lg:static">
          <button className="-ml-1 rounded p-2 hover:bg-muted lg:hidden" aria-label="Open navigation" aria-expanded={mobileOpen} onClick={() => setMobileOpen(true)}><Menu className="h-5 w-5" /></button>
          <h1 className="min-w-0 flex-1 truncate text-base font-semibold">{title}</h1>
          <span role="status" className={`flex items-center gap-1 text-xs ${online ? "text-success" : "text-destructive"}`}>
            <span className={`h-2.5 w-2.5 rounded-full ${online ? "bg-success" : "bg-destructive"}`} aria-hidden />
            <span className="sr-only sm:not-sr-only">{health.isPending ? "Checking backend" : online ? <><span className="hidden xl:inline">Local backend connected</span><span className="xl:hidden">Connected</span></> : <><span className="hidden xl:inline">Backend unreachable</span><span className="xl:hidden">Offline</span></>}</span>
          </span>
          <div role="group" aria-label="Theme" className="flex rounded-md border border-border">
            {THEMES.map(({ mode: m, label, icon: Icon }) => (
              <button key={m} aria-label={`${label} theme`} aria-pressed={mode === m} onClick={() => setMode(m)} className={`p-2 sm:p-2 ${mode === m ? "bg-muted text-primary" : "text-muted-foreground hover:bg-muted"}`}><Icon className="h-4 w-4" /></button>
            ))}
          </div>
          <span className="hidden text-xs text-muted-foreground xl:inline">v{APP_VERSION}</span>
        </header>
        <main id="main" className="mx-auto w-full max-w-7xl min-w-0 flex-1 p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:p-4 md:p-6 lg:pr-6"><ErrorBoundary variant="page" resetKey={pathname}><Outlet /></ErrorBoundary></main>
      </div>
    </div>
  );
}
