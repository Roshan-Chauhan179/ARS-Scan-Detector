// Best-effort description of the DEVICE THE BROWSER IS RUNNING ON. It says nothing about the computer that runs the ARS scanner.
export type DeviceClass = "phone" | "tablet" | "computer";

export function detectDevice(nav: Pick<Navigator, "userAgent" | "maxTouchPoints"> & { platform?: string } = navigator, screenWidth = typeof window !== "undefined" ? Math.min(window.screen?.width ?? 1024, window.screen?.height ?? 1024) : 1024): DeviceClass {
  const ua = nav.userAgent || "";
  if (/iPhone|iPod/i.test(ua)) return "phone";
  if (/iPad/i.test(ua)) return "tablet";
  // iPadOS 13+ reports itself as a Mac; a Mac with a touch screen is an iPad.
  if (/Macintosh|MacIntel/i.test(ua + (nav.platform ?? "")) && (nav.maxTouchPoints ?? 0) > 1) return "tablet";
  if (/Android/i.test(ua)) return /Mobile/i.test(ua) ? "phone" : "tablet";
  if (/Windows Phone|webOS|BlackBerry/i.test(ua)) return "phone";
  // Touch-first devices with a small physical screen that did not identify themselves above.
  if ((nav.maxTouchPoints ?? 0) > 1 && screenWidth < 600 && !/Windows NT|Macintosh|X11|CrOS/i.test(ua)) return "phone";
  return "computer";
}

/** Folder pickers (input webkitdirectory) are reliable on desktop browsers only; phones/tablets usually fall back to a plain file picker. */
export const folderPickerLikelySupported = (d: DeviceClass) => d === "computer";
