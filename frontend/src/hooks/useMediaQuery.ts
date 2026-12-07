import { useEffect, useState } from "react";

/** Reactive CSS media query. Used where CSS alone cannot adapt (chart axis widths and heights). */
export function useMediaQuery(query: string): boolean {
  const get = () => (typeof window !== "undefined" && typeof window.matchMedia === "function" ? window.matchMedia(query).matches : false);
  const [matches, setMatches] = useState(get);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const m = window.matchMedia(query);
    const on = () => setMatches(m.matches);
    on();
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, [query]);
  return matches;
}

/** Tailwind breakpoints: sm 640, md 768, lg 1024, xl 1280. */
export const useIsMobile = () => !useMediaQuery("(min-width: 640px)");
export const useIsDesktop = () => useMediaQuery("(min-width: 1024px)");
