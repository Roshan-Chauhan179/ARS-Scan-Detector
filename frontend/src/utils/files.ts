// Display helpers for duplicate results. They never decide whether files are duplicates: that is decided by the
// backend from the SHA-256 of the complete bytes, independent of name, extension and folder.
export type FileKind = "image" | "pdf" | "document" | "sheet" | "text" | "video" | "audio" | "archive" | "other";

const KINDS: Record<FileKind, string[]> = {
  image: [".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".svg", ".ico"],
  pdf: [".pdf"],
  document: [".doc", ".docx", ".odt", ".rtf", ".ppt", ".pptx"],
  sheet: [".xls", ".xlsx", ".ods", ".csv"],
  text: [".txt", ".md", ".log", ".json", ".xml", ".html", ".css", ".js", ".ts", ".py"],
  video: [".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm", ".flv", ".m4v"],
  audio: [".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"],
  archive: [".zip", ".rar", ".7z", ".tar", ".gz"],
  other: [],
};

export function fileKind(extension: string): FileKind {
  const e = (extension || "").toLowerCase();
  for (const k of Object.keys(KINDS) as FileKind[]) if (KINDS[k].includes(e)) return k;
  return "other";
}

/** Name of the folder that directly contains the file (works for Windows and POSIX paths). */
export function folderName(path: string): string {
  const parts = path.split(/[\\/]+/).filter(Boolean);
  return parts.length >= 2 ? parts[parts.length - 2] : "";
}

/** Full path of the containing folder. */
export function folderPath(path: string): string {
  const i = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\"));
  return i > 0 ? path.slice(0, i) : path;
}
