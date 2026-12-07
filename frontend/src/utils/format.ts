export function formatBytes(n: number): string {
  if (!Number.isFinite(n) || n <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const i = Math.min(Math.floor(Math.log(n) / Math.log(1024)), units.length - 1);
  const v = n / Math.pow(1024, i);
  return `${i === 0 ? v : v.toFixed(v >= 10 ? 0 : 1)} ${units[i]}`;
}
// Backend timestamps are naive UTC strings; append Z so the browser converts to local time.
export function formatDate(s: string | null): string {
  if (!s) return "-";
  const d = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(s) ? s : s + "Z");
  return isNaN(d.getTime()) ? "-" : d.toLocaleString();
}
export function durationSeconds(start: string | null, end: string | null): number | null {
  if (!start || !end) return null;
  const a = new Date(start + "Z").getTime(), b = new Date(end + "Z").getTime();
  return isNaN(a) || isNaN(b) ? null : Math.max(0, (b - a) / 1000);
}
export function formatDuration(sec: number | null | undefined): string {
  if (sec == null) return "-";
  if (sec < 60) return `${sec.toFixed(1)} s`;
  return `${Math.floor(sec / 60)} min ${Math.round(sec % 60)} s`;
}
export const shortHash = (h: string) => h.slice(0, 12);
