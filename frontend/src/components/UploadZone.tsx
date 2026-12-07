import { useCallback, useId, useRef, useState, type DragEvent, type KeyboardEvent } from "react";
import { toast } from "sonner";
import { CheckCircle2, Loader2, UploadCloud, X, XCircle } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api, uploadFile } from "../services/api";
import type { Scan } from "../types/api";
import { fileKey, typeLabel, validateSelection, type Rejection } from "../utils/upload";
import { formatBytes } from "../utils/format";
import { Button, Card } from "./common";
import { Progress } from "./ui/progress";
import { detectDevice } from "../utils/device";

type Status = "queued" | "uploading" | "done" | "error";
interface Entry { key: string; file: File; status: Status; progress: number; error?: string }

/** Drag-and-drop / click-to-browse upload. Files are copied by the backend into its workspace and scanned with the normal scan API. */
export default function UploadZone({ onStarted }: { onStarted: (scan: Scan) => void }) {
  const limitsQ = useQuery({ queryKey: ["upload-limits"], queryFn: api.uploadLimits, retry: false, staleTime: Infinity });
  const [entries, setEntries] = useState<Entry[]>([]), [rejected, setRejected] = useState<Rejection[]>([]);
  const [over, setOver] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState<string | null>(null);
  const depth = useRef(0), input = useRef<HTMLInputElement>(null), abort = useRef<AbortController | null>(null);
  const batch = useRef<{ id: string; folder: string } | null>(null);
  const hintId = useId();
  const limits = limitsQ.data;
  const touch = detectDevice() !== "computer";

  const add = useCallback((incoming: File[]) => {
    if (!limits || incoming.length === 0) return;
    setEntries((cur) => {
      const { accepted, rejected: bad } = validateSelection(cur.map((e) => e.file), incoming, limits);
      setRejected(bad);
      if (bad.length) toast.warning(`${bad.length} file(s) not added`, { description: bad.slice(0, 3).map((b) => `${b.name}: ${b.reason}`).join("\n") });
      return [...cur, ...accepted.map((file) => ({ key: fileKey(file), file, status: "queued" as Status, progress: 0 }))];
    });
    setError(null);
  }, [limits]);

  const onDrop = (e: DragEvent) => {
    e.preventDefault(); depth.current = 0; setOver(false);
    if (busy) return;
    const items: DataTransferItem[] = Array.from(e.dataTransfer.items ?? []);
    const dirs = items.filter((i) => i.kind === "file" && (i.webkitGetAsEntry?.()?.isDirectory ?? false)).length;
    if (dirs) toast.warning("Folders can't be dropped here", { description: "Drop individual files, or add the folder under 'Folders to scan'." });
    add(Array.from<File>(e.dataTransfer.files).filter((_, i) => !(items[i]?.webkitGetAsEntry?.()?.isDirectory)));
  };
  const onKey = (e: KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); if (!busy) input.current?.click(); } };
  const remove = (key: string) => { setEntries((c) => c.filter((x) => x.key !== key)); setRejected([]); };
  const patch = (key: string, p: Partial<Entry>) => setEntries((c) => c.map((x) => (x.key === key ? { ...x, ...p } : x)));

  const start = async () => {
    setBusy(true); setError(null); abort.current = new AbortController();
    try {
      if (!batch.current) { const b = await api.createUploadBatch(); batch.current = { id: b.batch_id, folder: b.folder }; }
      let failed = 0;
      for (const e of entries.filter((x) => x.status !== "done")) {
        patch(e.key, { status: "uploading", progress: 0, error: undefined });
        try { await uploadFile(batch.current.id, e.file, (p) => patch(e.key, { progress: p }), abort.current.signal); patch(e.key, { status: "done", progress: 1 }); }
        catch (err) {
          failed++; patch(e.key, { status: "error", error: (err as Error).message });
          if (abort.current.signal.aborted) break;
        }
      }
      if (failed) { setError(`${failed} file(s) could not be uploaded. Remove them or try again; nothing was scanned.`); return; }
      const scan = await api.createScan({ root_folders: [batch.current.folder], scan_name: "Uploaded files", recursive: true, extensions: [], excluded_dirs: [] });
      toast.success(`Scan #${scan.id} started`, { description: `${entries.length} file(s) uploaded` });
      setEntries([]); setRejected([]); batch.current = null; onStarted(scan);
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); abort.current = null; }
  };

  const total = entries.reduce((a, e) => a + e.file.size, 0);
  const ring = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background";
  return (
    <Card className="space-y-4 p-3 sm:p-4 xl:col-span-2">
      <div>
        <h3 className="font-medium">Upload files to scan</h3>
        <p className="text-xs text-muted-foreground">Uploaded files are copied into the ARS workspace on this computer and scanned there. Your originals are never changed or removed.</p>
      </div>
      <div role="button" tabIndex={0} aria-describedby={hintId} aria-disabled={busy || !limits}
        aria-label="Upload files: drag and drop here, or press Enter to browse"
        onClick={() => { if (!busy && limits) input.current?.click(); }} onKeyDown={onKey}
        onDragEnter={(e) => { e.preventDefault(); depth.current++; setOver(true); }}
        onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = busy ? "none" : "copy"; }}
        onDragLeave={() => { depth.current = Math.max(0, depth.current - 1); if (depth.current === 0) setOver(false); }}
        onDrop={onDrop}
        className={`flex cursor-pointer flex-col items-center gap-2 rounded-lg border-2 border-dashed px-3 py-6 text-center transition-colors sm:px-4 sm:py-10 ${ring} ${over ? "border-primary bg-primary/10" : "border-[var(--border-strong)] hover:bg-muted"} ${busy || !limits ? "cursor-not-allowed opacity-60" : ""}`}>
        <UploadCloud className={`h-10 w-10 ${over ? "text-primary" : "text-muted-foreground"}`} aria-hidden />
        <p className="text-base font-medium">{over ? "Drop to add files" : touch ? "Tap to choose files" : "Drag & Drop your files here"}</p>
        <p className="text-sm text-muted-foreground">{touch ? <span className="text-primary underline">browse files</span> : <>or <span className="text-primary underline">browse files</span></>}</p>
        <p id={hintId} className="text-xs text-muted-foreground">
          {limitsQ.isError ? "The upload service is not available. Start the backend." : limits
            ? `Any file type except programs and scripts (${limits.blocked_extensions.join(" ")}). Up to ${formatBytes(limits.max_file_bytes)} per file, ${limits.max_files} files at once.`
            : "Checking upload limits"}
        </p>
        <input ref={input} type="file" multiple className="sr-only" tabIndex={-1} aria-hidden data-testid="file-input"
          onChange={(e) => { add(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
      </div>

      {rejected.length > 0 && (
        <div role="alert" className="rounded-md border border-border bg-[var(--warning-bg)] p-3 text-sm">
          <p className="font-medium">Not added:</p>
          <ul className="mt-1 list-disc pl-5">{rejected.map((r, i) => <li key={i} className="break-all">{r.name}: {r.reason}</li>)}</ul>
        </div>
      )}

      {entries.length > 0 && (
        <div>
          <p className="mb-2 text-sm" aria-live="polite">{entries.length} file(s), {formatBytes(total)}</p>
          <ul className="max-h-[50dvh] divide-y divide-border overflow-auto rounded-md border border-border sm:max-h-72" aria-label="Selected files">
            {entries.map((e) => (
              <li key={e.key} className="flex items-center gap-2 px-2 py-2 text-sm sm:gap-3 sm:px-3">
                <div className="min-w-0 flex-1">
                  <p className="break-all font-medium">{e.file.name}</p>
                  <p className="text-xs text-muted-foreground">{formatBytes(e.file.size)} · {typeLabel(e.file)}</p>
                  {e.status === "uploading" && <Progress value={Math.round(e.progress * 100)} aria-label={`Uploading ${e.file.name}`} className="mt-1" />}
                  {e.status === "error" && <p role="alert" className="text-xs text-destructive">{e.error}</p>}
                </div>
                {e.status === "uploading" && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-label="Uploading" />}
                {e.status === "done" && <CheckCircle2 className="h-4 w-4 text-success" aria-label="Uploaded" />}
                {e.status === "error" && <XCircle className="h-4 w-4 text-destructive" aria-label="Failed" />}
                <button type="button" onClick={() => remove(e.key)} disabled={busy} aria-label={`Remove ${e.file.name}`}
                  className={`shrink-0 rounded p-2 hover:bg-muted disabled:opacity-40 ${ring}`}><X className="h-4 w-4" /></button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap [&>button]:w-full sm:[&>button]:w-auto">
        <Button onClick={start} disabled={busy || entries.length === 0 || !limits}>{busy ? "Uploading and scanning" : "Upload & Scan"}</Button>
        {busy && <Button variant="secondary" onClick={() => abort.current?.abort()}>Cancel</Button>}
        {!busy && entries.length > 0 && <Button variant="ghost" onClick={() => { setEntries([]); setRejected([]); setError(null); }}>Clear all</Button>}
      </div>
    </Card>
  );
}
