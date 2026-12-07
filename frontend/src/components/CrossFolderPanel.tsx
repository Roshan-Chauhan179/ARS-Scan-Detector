import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { FolderSearch, Trash2 } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, uploadFile } from "../services/api";
import type { LibraryMatch } from "../types/api";
import { validateSelection } from "../utils/upload";
import { formatBytes, formatDate } from "../utils/format";
import { Badge, Button, Card, ErrorState } from "./common";
import { detectDevice, folderPickerLikelySupported } from "../utils/device";

/** Shows files that also exist, byte for byte, in ANOTHER authorized folder on this computer (names and folder names are ignored).
 *  Folders are scanned only after the user authorizes them; this panel never deletes or changes any file. */
function MatchList({ items }: { items: LibraryMatch[] }) {
  return (
    <div className="space-y-3">
      {items.map((g) => (
        <Card key={g.sha256} className="p-3">
          <div className="mb-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
            <Badge tone="warning">{g.status}</Badge><Badge>{g.copies} copies</Badge><span>{g.kind} · {g.extension || "no extension"} · {formatBytes(g.file_size)}</span>
          </div>
          <p role="status" className="mb-2 text-sm font-medium">{g.message}</p>
          <div className="grid gap-3 text-sm sm:grid-cols-2">
            <div><p className="mb-1 text-xs font-medium text-muted-foreground">Selected folder / uploaded</p>
              <ul className="space-y-1">{g.source_files.map((f) => <li key={f.path} className="break-all"><span className="font-medium">{f.filename}</span><br /><span className="text-xs text-muted-foreground">{f.path}</span></li>)}</ul></div>
            <div><p className="mb-1 text-xs font-medium text-muted-foreground">Also found in</p>
              <ul className="space-y-1">{g.other_files.map((f) => <li key={f.path} className="break-all"><span className="font-medium">{f.filename}</span><br /><span className="text-xs text-muted-foreground">{f.path}</span></li>)}</ul></div>
          </div>
          <p className="mt-2 font-mono text-xs text-muted-foreground break-all">SHA-256 {g.sha256}</p>
        </Card>
      ))}
    </div>
  );
}

export default function CrossFolderPanel() {
  const qc = useQueryClient();
  const foldersQ = useQuery({ queryKey: ["library-folders"], queryFn: api.libraryFolders, retry: false });
  const infoQ = useQuery({ queryKey: ["local-info"], queryFn: api.localInfo, retry: false, staleTime: Infinity });
  const limitsQ = useQuery({ queryKey: ["upload-limits"], queryFn: api.uploadLimits, retry: false, staleTime: Infinity });
  const [path, setPath] = useState(""), [allow, setAllow] = useState(false), [selected, setSelected] = useState<number | null>(null);
  const [uploadResult, setUploadResult] = useState<{ groups: LibraryMatch[]; checked: number; skipped: number; folders: number } | null>(null);
  const [uploading, setUploading] = useState(false), [uploadError, setUploadError] = useState<string | null>(null);
  const fileIn = useRef<HTMLInputElement>(null), dirIn = useRef<HTMLInputElement>(null);
  const folders = foldersQ.data?.items ?? [];

  const jobQ = useQuery({ queryKey: ["library-status"], queryFn: api.libraryStatus, retry: false, refetchInterval: (q) => (q.state.data?.status === "running" ? 700 : false) });
  const running = jobQ.data?.status === "running";
  const prevRunning = useRef(false);
  useEffect(() => {
    if (prevRunning.current && !running) { qc.invalidateQueries({ queryKey: ["library-folders"] }); qc.invalidateQueries({ queryKey: ["library-matches"] }); }
    prevRunning.current = running;
  }, [running, qc]);
  useEffect(() => { if (selected == null && folders.length) setSelected(folders[folders.length - 1].id); }, [folders, selected]);

  const indexM = useMutation({ mutationFn: () => api.libraryIndex(), onSuccess: () => jobQ.refetch(), onError: (e) => toast.error((e as Error).message) });
  const addM = useMutation({
    mutationFn: () => api.libraryAuthorize(path.trim()),
    onSuccess: async (f) => { toast.success("Folder authorized", { description: f.path }); setPath(""); setAllow(false); setSelected(f.id); await foldersQ.refetch(); indexM.mutate(); },
    onError: (e) => toast.error((e as Error).message),
  });
  const forgetM = useMutation({
    mutationFn: (id: number) => api.libraryForget(id),
    onSuccess: (_r, id) => { if (selected === id) setSelected(null); foldersQ.refetch(); qc.invalidateQueries({ queryKey: ["library-matches"] }); toast.success("Folder removed from the index", { description: "Your files were not touched." }); },
    onError: (e) => toast.error((e as Error).message),
  });
  const matchesQ = useQuery({ queryKey: ["library-matches", selected], queryFn: () => api.libraryMatches(selected!, 50, 0), enabled: selected != null && !running, retry: false });

  const pick = async () => { try { const r = await api.pickFolder(); if (r.path) setPath(r.path); } catch (e) { toast.error((e as Error).message); } };

  const checkFiles = async (files: File[]) => {
    const limits = limitsQ.data;
    if (!limits || files.length === 0) return;
    setUploading(true); setUploadError(null); setUploadResult(null);
    try {
      const { accepted, rejected } = validateSelection([], files, limits);
      if (rejected.length) toast.warning(`${rejected.length} file(s) not checked`, { description: rejected.slice(0, 3).map((r) => `${r.name}: ${r.reason}`).join("\n") });
      if (accepted.length === 0) return;
      const b = await api.createUploadBatch();
      for (const f of accepted) await uploadFile(b.batch_id, f, () => undefined);
      const r = await api.libraryCheckUpload(b.batch_id);
      setUploadResult({ groups: r.groups, checked: r.checked, skipped: r.skipped.length, folders: r.indexed_folders });
    } catch (e) { setUploadError((e as Error).message); }
    finally { setUploading(false); }
  };

  const input = "rounded-md border border-[var(--border-strong)] bg-card px-3 py-2 text-sm";
  const device = detectDevice(), dirOk = folderPickerLikelySupported(device);
  const job = jobQ.data;
  return (
    <Card className="mb-4 space-y-4 p-3 sm:p-4">
      <div>
        <h3 className="flex items-center gap-2 font-medium"><FolderSearch className="h-4 w-4" aria-hidden />Cross-folder duplicates on this computer</h3>
        <p className="text-xs text-muted-foreground">Authorize the folders ARS may read (for example r.s, r.a, Downloads, Documents, Desktop). Files are compared by SHA-256 content, so different names and folders don't matter. Only paths and hashes are kept, on this computer. Files are never uploaded, changed or deleted.</p>
      </div>

      <div className="space-y-2">
        <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-end [&>button]:w-full sm:[&>button]:w-auto">
          <div className="min-w-0 flex-1 sm:min-w-[260px]"><label htmlFor="lib-path" className="mb-1 block text-xs text-muted-foreground">Folder to authorize (full path)</label>
            <input id="lib-path" className={`${input} w-full`} value={path} onChange={(e) => setPath(e.target.value)} placeholder="C:\Users\me\r.s" /></div>
          {infoQ.data?.folder_picker && <Button variant="secondary" onClick={pick}>Browse…</Button>}
          <Button onClick={() => addM.mutate()} disabled={!path.trim() || !allow || addM.isPending || running}>Authorize & scan</Button>
        </div>
        <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={allow} onChange={(e) => setAllow(e.target.checked)} />
          <span>I allow ARS Scan Detector to read the files in this folder and its subfolders to find duplicates. Nothing is deleted or modified.</span></label>
      </div>

      {foldersQ.isError ? <ErrorState error={foldersQ.error} onRetry={() => foldersQ.refetch()} /> : folders.length === 0 ? (
        <p className="text-sm text-muted-foreground">No folders authorized yet. Add at least two folders to find files that exist in both.</p>
      ) : (
        <div>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <p className="text-sm font-medium">Authorized folders</p>
            <Button variant="secondary" onClick={() => indexM.mutate()} disabled={running || indexM.isPending}>{running ? "Scanning…" : "Re-scan all"}</Button>
            {running && <Button variant="ghost" onClick={() => api.libraryCancel()}>Cancel</Button>}
          </div>
          {running && job && <p role="status" className="mb-2 text-xs text-muted-foreground">Indexing folder {Math.min(job.done_folders + 1, job.total_folders)} of {job.total_folders}: {job.progress.seen ?? 0} files checked, {job.progress.hashed ?? 0} hashed, {job.progress.reused ?? 0} unchanged.</p>}
          {job?.status === "failed" && <p role="alert" className="mb-2 text-sm text-destructive">{job.message}</p>}
          {job && job.errors.length > 0 && !running && <p className="mb-2 text-xs text-muted-foreground">{job.errors.length} file(s) could not be read and were skipped.</p>}
          <ul className="divide-y divide-border rounded-md border border-border">
            {folders.map((f) => (
              <li key={f.id} className="flex items-center gap-2 px-2 py-2 text-sm sm:px-3">
                <label className="flex min-w-0 flex-1 items-center gap-2"><input type="radio" name="lib-folder" checked={selected === f.id} onChange={() => setSelected(f.id)} />
                  <span className="min-w-0"><span className="break-all font-medium">{f.path}</span><br /><span className="text-xs text-muted-foreground">{f.last_indexed_at ? `${f.file_count} files indexed · ${formatDate(f.last_indexed_at)}` : "not indexed yet"}</span></span></label>
                <button type="button" onClick={() => forgetM.mutate(f.id)} disabled={running || forgetM.isPending} aria-label={`Remove ${f.path} from the index`} title="Remove from index (files are not touched)" className="shrink-0 rounded p-2 hover:bg-muted disabled:opacity-40"><Trash2 className="h-4 w-4" /></button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {selected != null && !running && matchesQ.data && (
        <div>
          <p className="mb-2 text-sm font-medium" aria-live="polite">
            {matchesQ.data.total} file group(s) in {matchesQ.data.folder.path} also exist in {matchesQ.data.compared_folders} other authorized folder(s).
          </p>
          {matchesQ.data.compared_folders === 0 && <p className="text-sm text-muted-foreground">Authorize at least one more folder to compare against.</p>}
          {!matchesQ.data.indexed && <p className="text-sm text-muted-foreground">This folder has not been indexed yet. Use "Re-scan all".</p>}
          <MatchList items={matchesQ.data.items} />
        </div>
      )}
      {matchesQ.isError && <ErrorState error={matchesQ.error} onRetry={() => matchesQ.refetch()} />}

      <div className="border-t border-border pt-3">
        <p className="mb-1 text-sm font-medium">Check individual files or a folder you pick in the browser</p>
        <p className="mb-2 text-xs text-muted-foreground">Chosen files are copied to the ARS workspace on this computer and compared with every indexed folder. They are not added to the index.</p>
        <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap [&>button]:w-full sm:[&>button]:w-auto">
          <Button variant="secondary" disabled={uploading || !limitsQ.data || folders.length === 0} onClick={() => fileIn.current?.click()}>Choose files…</Button>
          <Button variant="secondary" disabled={uploading || !limitsQ.data || folders.length === 0} onClick={() => dirIn.current?.click()}>Choose folder…</Button>
          {uploading && <span role="status" className="self-center text-sm">Checking…</span>}
        </div>
        {!dirOk && <p className="mt-2 text-xs text-muted-foreground">On a {device === "phone" ? "phone" : "tablet"}, “Choose folder…” often opens an ordinary file picker or may not work in this browser (not tested). Use “Choose files…” instead.</p>}
        <input ref={fileIn} type="file" multiple className="sr-only" tabIndex={-1} aria-hidden onChange={(e) => { void checkFiles(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
        <input ref={dirIn} type="file" multiple className="sr-only" tabIndex={-1} aria-hidden {...({ webkitdirectory: "" } as Record<string, string>)} onChange={(e) => { void checkFiles(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
        {uploadError && <p role="alert" className="mt-2 text-sm text-destructive">{uploadError}</p>}
        {uploadResult && (
          <div className="mt-3">
            <p className="mb-2 text-sm font-medium" aria-live="polite">{uploadResult.groups.length === 0 ? `No identical copies found for the ${uploadResult.checked} file(s) checked.` : `${uploadResult.groups.length} duplicate group(s) found among ${uploadResult.checked} file(s) checked.`}{uploadResult.skipped ? ` ${uploadResult.skipped} skipped.` : ""}</p>
            <MatchList items={uploadResult.groups} />
          </div>
        )}
      </div>
    </Card>
  );
}
