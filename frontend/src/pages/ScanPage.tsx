import { useEffect, useRef, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { FolderOpen, HardDrive, Plus, X } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../services/api";
import { TERMINAL, useScanProgress } from "../hooks/useScanProgress";
import { Button, Card, ErrorState, PageHeader, StatusBadge } from "../components/common";
import { Progress } from "../components/ui/progress";
import UploadZone from "../components/UploadZone";
import SiblingPicker from "../components/SiblingPicker";
import CompatNotice from "../components/CompatNotice";
import { formatBytes, formatDuration } from "../utils/format";

const splitList = (s: string, sep: RegExp) => s.split(sep).map((x) => x.trim()).filter(Boolean);

function ProgressPanel({ scanId }: { scanId: number }) {
  const qc = useQueryClient();
  const { progress: p, error } = useScanProgress(scanId);
  const cancel = useMutation({ mutationFn: () => api.cancelScan(scanId) });
  const done = p ? TERMINAL.includes(p.status) : false;
  const errors = useQuery({ queryKey: ["scan-errors", scanId, done], queryFn: () => api.scanErrors(scanId), enabled: done });
  useEffect(() => {
    if (!done) return;
    for (const k of ["dashboard", "scans", "duplicates", "analytics", "cleanup", "cleanup-summary"]) qc.invalidateQueries({ queryKey: [k] });
    if (p?.status === "completed") toast.success(`Scan #${scanId} finished`, { description: `${p.files_discovered.toLocaleString()} files scanned` });
    else if (p?.status === "cancelled") toast.warning(`Scan #${scanId} was cancelled`);
    else if (p?.status === "failed") toast.error(`Scan #${scanId} failed`);
  }, [done]); // eslint-disable-line react-hooks/exhaustive-deps
  if (error) return <ErrorState error={new Error(error)} />;
  if (!p) return <p role="status" className="text-sm text-muted-foreground">Connecting to scan progress</p>;
  const hashing = p.phase === "hashing";
  return (
    <Card className="space-y-3 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-medium">Scan #{scanId}</h3><StatusBadge status={p.status} /></div>
      <div aria-live="polite" className="space-y-2 text-sm">
        {p.percent != null ? (
          <div><Progress value={p.percent} aria-label="Hashing progress" /><p className="mt-1">{p.percent}% of candidate files hashed</p></div>
        ) : (
          <p>{p.status === "running" || p.status === "cancelling" ? (hashing ? "Hashing files" : "Discovering files. Total work is not known yet.") : p.status === "completed" ? "Finished." : "Stopped."}</p>
        )}
        <p>Files discovered: <strong>{p.files_discovered.toLocaleString()}</strong></p>
        {p.files_to_hash != null && <p>Hashed: <strong>{p.files_processed ?? 0}</strong> of {p.files_to_hash}</p>}
        {p.current_file && <p className="break-all text-muted-foreground">Current file: {p.current_file}</p>}
        <p>Elapsed: {formatDuration(p.elapsed_seconds)}</p>
        {done && p.status === "completed" && <p>Duplicate groups: <strong>{p.duplicate_groups ?? 0}</strong>, recoverable: <strong>{formatBytes(p.recoverable_bytes ?? 0)}</strong>. <Link className="text-primary underline" to="/duplicates">Review duplicates</Link></p>}
        {done && p.status === "completed" && <p className="text-muted-foreground">Also review: <Link className="text-primary underline" to="/large-files">large files</Link>, <Link className="text-primary underline" to="/junk-files">junk files</Link>, <Link className="text-primary underline" to="/empty-folders">empty folders</Link>.</p>}
      </div>
      {!done && <Button variant="secondary" className="w-full sm:w-auto" disabled={cancel.isPending || p.status === "cancelling"} onClick={() => cancel.mutate()}>Cancel scan</Button>}
      {cancel.isError && <p role="alert" className="text-sm text-destructive">{(cancel.error as Error).message}</p>}
      {done && errors.data && errors.data.length > 0 && (
        <div><h4 className="font-medium">Warnings and errors ({errors.data.length})</h4>
          <ul className="mt-1 max-h-48 overflow-auto text-sm">{errors.data.map((e, i) => <li key={i} className="break-all"><span className="text-muted-foreground">{e.file_path}</span>: {e.error_message}</li>)}</ul></div>
      )}
    </Card>
  );
}

export default function ScanPage() {
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const activeId = Number(params.get("scan")) || null;
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const [roots, setRoots] = useState<string[]>([]), [files, setFiles] = useState<string[]>([]), [fileDraft, setFileDraft] = useState(""), [draft, setDraft] = useState(""), [recursive, setRecursive] = useState(true), [exts, setExts] = useState(""), [excl, setExcl] = useState(""), [largeMb, setLargeMb] = useState("100");
  const seeded = useRef(false);
  useEffect(() => {
    if (settings.data && !seeded.current) {
      seeded.current = true;
      setRecursive(settings.data.default_recursive); setExts(settings.data.default_extensions.join(", ")); setExcl(settings.data.excluded_dirs.join("\n"));
    }
  }, [settings.data]);
  const info = useQuery({ queryKey: ["local-info"], queryFn: api.localInfo, retry: false, staleTime: Infinity });
  const addRoot = (p: string) => { const v = p.trim(); if (v && !roots.includes(v)) setRoots((r) => [...r, v]); setDraft(""); };
  const addFile = (p: string) => { const v = p.trim(); if (v && !files.includes(v)) setFiles((f) => [...f, v]); setFileDraft(""); };
  const addRoots = (ps: string[]) => setRoots((r) => [...r, ...ps.filter((p) => !r.includes(p))]);
  const pick = useMutation({
    mutationFn: api.pickFolder,
    onSuccess: (r) => { if (r.path) addRoot(r.path); },
    onError: (e) => toast.error((e as Error).message),
  });
  const start = useMutation({
    mutationFn: () => api.createScan({ root_folders: draft.trim() && !roots.includes(draft.trim()) ? [...roots, draft.trim()] : roots, files: fileDraft.trim() && !files.includes(fileDraft.trim()) ? [...files, fileDraft.trim()] : files, recursive, extensions: splitList(exts, /[,\s]+/), excluded_dirs: splitList(excl, /\r?\n/), large_file_mb: Math.max(1, Math.floor(Number(largeMb)) || 100) }),
    onSuccess: (s) => { setParams({ scan: String(s.id) }); setDraft(""); setFileDraft(""); qc.invalidateQueries({ queryKey: ["scans"] }); toast.info(`Scan #${s.id} started`); },
    onError: (e) => toast.error((e as Error).message),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); start.mutate(); };
  const input = "w-full rounded-md border border-[var(--border-strong)] bg-card px-3 py-2 text-sm";
  const err = start.error as ApiError | null;
  return (
    <>
      <PageHeader title="Scan Files" />
      <CompatNotice />
      <div className="grid gap-4 xl:grid-cols-2">
        <Card className="p-4">
          <form onSubmit={submit} className="space-y-4">
            <div>
              <label htmlFor="root" className="mb-1 block text-sm font-medium">Folders to scan (absolute paths)</label>
              {roots.length > 0 && (
                <ul className="mb-2 space-y-1" aria-label="Selected folders">
                  {roots.map((r) => (
                    <li key={r} className="flex items-center gap-2 rounded-md border border-border px-2 py-1 text-sm">
                      <span className="min-w-0 flex-1 break-all">{r}</span>
                      <SiblingPicker folder={r} existing={roots} onAdd={addRoots} />
                      <button type="button" aria-label={`Remove ${r}`} className="shrink-0 rounded p-2 hover:bg-muted" onClick={() => setRoots(roots.filter((x) => x !== r))}><X className="h-4 w-4" /></button>
                    </li>
                  ))}
                </ul>
              )}
              <div className="flex flex-col gap-2 sm:flex-row">
                <input id="root" className={input} value={draft} onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addRoot(draft); } }} placeholder="C:\Users\You\Documents" />
                <Button type="button" variant="secondary" className="sm:shrink-0" onClick={() => addRoot(draft)} disabled={!draft.trim()} aria-label="Add folder"><Plus className="h-4 w-4" />Add</Button>
              </div>
              {info.data?.folder_picker && <Button type="button" variant="secondary" className="mt-2 w-full sm:w-auto" disabled={pick.isPending} onClick={() => pick.mutate()}><FolderOpen className="h-4 w-4" />{pick.isPending ? "Waiting for dialog" : "Browse for a folder"}</Button>}
              {info.data && info.data.drives.length > 0 && info.data.platform === "windows" && (
                <p className="mt-2 flex flex-wrap items-start gap-1 text-xs text-muted-foreground"><HardDrive className="h-3 w-3" aria-hidden />Drives detected: {info.data.drives.join("  ")} (choose a folder on a drive; whole drives are not allowed)</p>
              )}
              <p className="mt-1 text-xs text-muted-foreground">Add one or more folders; duplicates are found across all of them. Folders inside another selected folder are scanned once. Drive roots and Windows system folders are rejected by the backend.{!info.data?.folder_picker && " The folder dialog is only available when the ARS local agent runs on this computer; otherwise type the path. Paths are always read on the computer that runs the scanner, not on the device showing this page."}</p>
            </div>
            <div>
              <label htmlFor="file" className="mb-1 block text-sm font-medium">Individual files (optional, absolute paths)</label>
              {files.length > 0 && (
                <ul className="mb-2 space-y-1" aria-label="Selected files">
                  {files.map((f) => (
                    <li key={f} className="flex items-center gap-2 rounded-md border border-border px-2 py-1 text-sm">
                      <span className="min-w-0 flex-1 break-all">{f}</span>
                      <button type="button" aria-label={`Remove ${f}`} className="shrink-0 rounded p-2 hover:bg-muted" onClick={() => setFiles(files.filter((x) => x !== f))}><X className="h-4 w-4" /></button>
                    </li>
                  ))}
                </ul>
              )}
              <div className="flex flex-col gap-2 sm:flex-row">
                <input id="file" className={input} value={fileDraft} onChange={(e) => setFileDraft(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addFile(fileDraft); } }} placeholder="C:\Users\You\Pictures\photo.jpg" />
                <Button type="button" variant="secondary" className="sm:shrink-0" onClick={() => addFile(fileDraft)} disabled={!fileDraft.trim()} aria-label="Add file"><Plus className="h-4 w-4" />Add</Button>
              </div>
              <p className="mt-1 text-xs text-muted-foreground">Files and folders can be mixed. Files are matched only by their exact bytes (SHA-256), never by name or extension. Use the upload area below to pick files or folders from a phone or tablet.</p>
            </div>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={recursive} onChange={(e) => setRecursive(e.target.checked)} /> Include subfolders</label>
            <div><label htmlFor="exts" className="mb-1 block text-sm font-medium">File extensions (optional)</label><input id="exts" className={input} value={exts} onChange={(e) => setExts(e.target.value)} placeholder="pdf, docx, jpg" /><p className="mt-1 text-xs text-muted-foreground">Leave empty to scan every file type.</p></div>
            <div><label htmlFor="lmb" className="mb-1 block text-sm font-medium">Large file threshold (MB)</label><input id="lmb" type="number" min={1} step={1} className={input} value={largeMb} onChange={(e) => setLargeMb(e.target.value)} /><p className="mt-1 text-xs text-muted-foreground">Files at or above this size are listed under Large Files. Large files, junk files and empty folders are detected during the same scan. Nothing is removed without your confirmation.</p></div>
            <div><label htmlFor="excl" className="mb-1 block text-sm font-medium">Excluded folders (one path per line)</label><textarea id="excl" rows={3} className={input} value={excl} onChange={(e) => setExcl(e.target.value)} /></div>
            {err && <div role="alert" className="text-sm text-destructive">{err.message}{Array.isArray(err.details) && <ul>{(err.details as { field: string; message: string }[]).map((d, i) => <li key={i}>{d.field}: {d.message}</li>)}</ul>}</div>}
            <Button type="submit" className="w-full sm:w-auto" disabled={start.isPending || (roots.length === 0 && files.length === 0 && !draft.trim() && !fileDraft.trim())}>{start.isPending ? "Starting" : "Start scan"}</Button>
          </form>
        </Card>
        {activeId ? <ProgressPanel key={activeId} scanId={activeId} /> : <Card className="p-4 text-sm text-muted-foreground">Live progress appears here after you start a scan. It is streamed from the backend and is not simulated.</Card>}
        <UploadZone onStarted={(s) => { setParams({ scan: String(s.id) }); qc.invalidateQueries({ queryKey: ["scans"] }); }} />
      </div>
    </>
  );
}
