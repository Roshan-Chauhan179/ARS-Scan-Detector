import { describe, expect, it } from "vitest";
import { detectDevice, folderPickerLikelySupported } from "./device";

const n = (userAgent: string, maxTouchPoints = 0, platform = "") => ({ userAgent, maxTouchPoints, platform });
describe("detectDevice", () => {
  it("recognises iPhone, iPad and iPadOS-as-Mac", () => {
    expect(detectDevice(n("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)", 5), 390)).toBe("phone");
    expect(detectDevice(n("Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X)", 5), 820)).toBe("tablet");
    expect(detectDevice(n("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", 5, "MacIntel"), 820)).toBe("tablet");
  });
  it("separates Android phones from tablets", () => {
    expect(detectDevice(n("Mozilla/5.0 (Linux; Android 14; Pixel 8) Mobile Safari/537.36", 5), 412)).toBe("phone");
    expect(detectDevice(n("Mozilla/5.0 (Linux; Android 14; SM-X710) Safari/537.36", 5), 800)).toBe("tablet");
  });
  it("treats Windows, Mac and Linux desktops as computers", () => {
    expect(detectDevice(n("Mozilla/5.0 (Windows NT 10.0; Win64; x64)", 0), 1920)).toBe("computer");
    expect(detectDevice(n("Mozilla/5.0 (Windows NT 10.0; Win64; x64)", 10), 1366)).toBe("computer"); // touch laptop
    expect(detectDevice(n("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", 0, "MacIntel"), 1440)).toBe("computer");
  });
  it("only expects folder pickers on computers", () => {
    expect(folderPickerLikelySupported("computer")).toBe(true);
    expect(folderPickerLikelySupported("phone")).toBe(false);
    expect(folderPickerLikelySupported("tablet")).toBe(false);
  });
});
