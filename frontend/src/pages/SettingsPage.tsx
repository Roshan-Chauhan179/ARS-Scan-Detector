import { toast } from "sonner";
import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";
import type { Settings } from "../types/api";
import { useTheme, type ThemeMode } from "../hooks/useTheme";
import { Button, Card, ErrorState, Loading, Modal, PageHeader } from "../components/common";

const DEFAULTS: Settings = { theme: "system", default_recursive: true, default_extensions: [], excluded_dirs: [] };

export default function SettingsPage() {
  const qc = useQueryClient();
  const { mode, setMode } = useTheme();
  const q = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const [recursive, setRecursive] = useState(true), [exts, setExts] = useState(""), [excl, setExcl] = useState("");
  const [confirmClear, setConfirmClear] = useState(false), [msg, setMsg] = useState("");
  const load = (s: typeof DEFAULTS) => { setRecursive(s.default_recursive); setExts(s.default_extensions.join(", ")); setExcl(s.excluded_dirs.join("\n")); };
  useEffect(() => { if (q.data) load(q.data); }, [q.data]);
  const save = useMutation({
    mutationFn: (b: Parameters<typeof api.saveSettings>[0]) => api.saveSettings(b),
    onSuccess: (s) => { qc.setQueryData(["settings"], s); setMsg("Settings saved."); toast.success("Settings saved"); },
    onError: (e) => toast.error((e as Error).message),
  });
  const clear = useMutation({ mutationFn: api.clearHistory, onSuccess: (r) => { setConfirmClear(false); setMsg(`Cleared ${r.deleted_scans} scan records. No files were touched.`); toast.success(`Cleared ${r.deleted_scans} scan records`, { description: "No files were touched." }); qc.invalidateQueries(); } });
  if (q.isPending) return <Loading />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const submit = (e: FormEvent) => { e.preventDefault(); setMsg("");
    save.mutate({ default_recursive: recursive, default_extensions: exts.split(/[,\s]+/).filter(Boolean), excluded_dirs: excl.split(/\r?\n/).map((x) => x.trim()).filter(Boolean) }); };
  const pickTheme = (m: ThemeMode) => { setMode(m); save.mutate({ theme: m }); };
  const input = "w-full rounded-md border border-[var(--border-strong)] bg-card px-3 py-2 text-sm";
  return (
    <>
      <PageHeader title="Settings" />
      <div className="max-w-2xl space-y-4">
        <Card className="p-4"><fieldset><legend className="mb-2 font-medium">Appearance</legend>
          <div className="flex flex-wrap gap-x-6 gap-y-3 text-sm">{(["light", "dark", "system"] as ThemeMode[]).map((m) => <label key={m} className="flex items-center gap-2"><input type="radio" name="theme" checked={mode === m} onChange={() => pickTheme(m)} />{m[0].toUpperCase() + m.slice(1)}</label>)}</div></fieldset></Card>
        <Card className="p-4"><form onSubmit={submit} className="space-y-4">
          <h3 className="font-medium">Default scan behavior</h3>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={recursive} onChange={(e) => setRecursive(e.target.checked)} />Include subfolders by default</label>
          <div><label htmlFor="se" className="mb-1 block text-sm">Default file extensions</label><input id="se" className={input} value={exts} onChange={(e) => setExts(e.target.value)} placeholder="pdf, docx" /></div>
          <div><label htmlFor="sx" className="mb-1 block text-sm">Excluded folders (one per line)</label><textarea id="sx" rows={3} className={input} value={excl} onChange={(e) => setExcl(e.target.value)} /></div>
          <div className="flex flex-col gap-2 sm:flex-row [&>button]:w-full sm:[&>button]:w-auto"><Button type="submit" disabled={save.isPending}>Save</Button><Button type="button" variant="secondary" onClick={() => { load(DEFAULTS); save.mutate(DEFAULTS); setMode("system"); }}>Reset to defaults</Button></div>
          {save.isError && <p role="alert" className="text-sm text-destructive">{(save.error as Error).message}</p>}
        </form></Card>
        <Card className="p-4 text-sm"><h3 className="mb-2 font-medium">History and privacy</h3>
          <p className="mb-3 text-muted-foreground">Scan history is stored only in the local database on this computer. Clearing it removes scan records, not your files.</p>
          <Button variant="danger" className="w-full sm:w-auto" onClick={() => setConfirmClear(true)}>Clear scan history</Button></Card>
        <p role="status" className="text-sm">{msg}</p>
      </div>
      <Modal open={confirmClear} onClose={() => setConfirmClear(false)} title="Clear scan history?">
        <p className="mb-3 text-sm">All scan, duplicate and deletion history records will be removed from the local database. Files on disk are not affected.</p>
        {clear.isError && <p role="alert" className="mb-2 text-sm text-destructive">{(clear.error as Error).message}</p>}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end [&>button]:w-full sm:[&>button]:w-auto"><Button variant="secondary" onClick={() => setConfirmClear(false)}>Cancel</Button><Button variant="danger" disabled={clear.isPending} onClick={() => clear.mutate()}>Clear history</Button></div>
      </Modal>
    </>
  );
}
