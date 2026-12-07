import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Link } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";
import type { EmptyFolderDeleteOut, EmptyFolderPreview, EmptyFolderStatus } from "../types/api";
import { Badge, Button, Card, DesktopOnly, EmptyState, ErrorState, FIELD, Loading, MobileList, Modal, PageHeader, TableWrap, Td, Th } from "../components/common";

const PAGE = 25;
const TONE: Record<EmptyFolderStatus, "neutral" | "success" | "warning" | "danger"> = { ready: "neutral", deleted: "success", skipped: "warning", failed: "danger" };

export default function EmptyFolders() {
  const qc = useQueryClient();
  const [page, setPage] = useState(0), [text, setText] = useState(""), [q, setQ] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [preview, setPreview] = useState<EmptyFolderPreview | null>(null), [result, setResult] = useState<EmptyFolderDeleteOut | null>(null), [ack, setAck] = useState(false);
  useEffect(() => { const t = setTimeout(() => { setQ(text.trim()); setPage(0); }, 300); return () => clearTimeout(t); }, [text]);

  const list = useQuery({ queryKey: ["cleanup", "empty_folder", page, q], queryFn: () => api.cleanupItems("empty_folder", PAGE, page * PAGE, q || undefined, "path"), placeholderData: (p) => p });
  const scanId = list.data?.scan_id ?? null;
  const ids = [...selected];

  const refreshAll = () => { for (const k of ["cleanup", "cleanup-summary", "dashboard", "scans", "history"]) qc.invalidateQueries({ queryKey: [k] }); };
  // "Select all" covers every detected folder (all pages, current search), not only the visible page.
  const selectAll = useMutation({
    mutationFn: async () => {
      const total = list.data?.total ?? 0, out: number[] = [];
      for (let off = 0; off < total; off += 200) out.push(...(await api.cleanupItems("empty_folder", 200, off, q || undefined, "path")).items.map((i) => i.id));
      return out;
    },
    onSuccess: (all) => setSelected(new Set(all)),
    onError: (e) => toast.error((e as Error).message),
  });
  const previewM = useMutation({ mutationFn: () => api.emptyFoldersPreview({ scan_id: scanId!, item_ids: ids }), onSuccess: (p) => { setPreview(p); setAck(false); } });
  const deleteM = useMutation({
    mutationFn: () => api.emptyFoldersDelete({ scan_id: scanId!, item_ids: ids }),
    onSuccess: (r) => {
      setResult(r); setPreview(null); setSelected(new Set());
      if (r.failed === 0 && r.skipped === 0) toast.success(`${r.deleted} empty folder(s) deleted`);
      else toast.warning(`${r.deleted} deleted, ${r.skipped} skipped, ${r.failed} failed`, { description: "Folders that were not empty or not accessible were left untouched." });
      refreshAll();
    },
    onError: (e) => { setPreview(null); toast.error((e as Error).message); },
  });
  const toggle = (id: number) => setSelected((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });

  if (list.isPending) return <Loading label="Loading empty folders" />;
  if (list.isError) return <ErrorState error={list.error} onRetry={() => list.refetch()} />;
  const d = list.data, pages = Math.max(1, Math.ceil(d.total / PAGE));
  const pageIds = d.items.map((i) => i.id), allOnPage = pageIds.length > 0 && pageIds.every((i) => selected.has(i));
  const busy = selectAll.isPending || previewM.isPending || deleteM.isPending;
  const lastStatus = new Map(result?.results.map((r) => [r.id, r]) ?? []);
  return (
    <>
      <PageHeader title="Empty Folders">
        <Button variant="secondary" onClick={() => { list.refetch(); setResult(null); refreshAll(); }} disabled={list.isFetching} aria-label="Refresh empty folders"><RefreshCw className={`h-4 w-4 ${list.isFetching ? "animate-spin motion-reduce:animate-none" : ""}`} aria-hidden />Refresh</Button>
      </PageHeader>
      <p className="mb-3 text-sm text-muted-foreground">Folders that contain nothing at all: no files and no subfolders. Folders that only hold other empty folders are listed too, but are skipped when you delete, because removing them would remove the subfolders as well. The folders you scanned are never listed themselves.</p>
      {result && (
        <Card className="mb-4 space-y-2 p-4 text-sm" >
          <p role="status" className="font-medium">Processed {result.processed}: {result.deleted} deleted, {result.skipped} skipped, {result.failed} failed.</p>
          {(["deleted", "skipped", "failed"] as const).map((st) => { const rows = result.results.filter((r) => r.status === st); return rows.length > 0 && (
            <div key={st}><h3 className="font-medium"><Badge tone={TONE[st]}>{st}</Badge> {rows.length}</h3>
              <ul className="mt-1 max-h-40 overflow-auto">{rows.map((r) => <li key={r.id} className="break-all">{r.path}{st !== "deleted" && <span className="text-muted-foreground">: {r.message}</span>}</li>)}</ul></div>); })}
        </Card>
      )}
      {d.scan_id == null ? (
        <EmptyState title="No completed scan yet" action={<Link to="/scan" className="text-sm text-primary underline">Run a scan</Link>}>Choose folders to scan first. Nothing is searched until you select a folder.</EmptyState>
      ) : d.total === 0 && !q ? (
        <EmptyState title="No empty folders were found in the latest scan." action={<Link to="/scan" className="text-sm text-primary underline">Scan another folder</Link>}>Results come from scan #{d.scan_id} only.</EmptyState>
      ) : (
        <>
          <div className="mb-3 grid gap-3 sm:flex sm:flex-wrap sm:items-end [&>button]:w-full sm:[&>button]:w-auto">
            <div><label htmlFor="eq" className="mb-1 block text-xs text-muted-foreground">Search paths</label><input id="eq" className={FIELD} value={text} onChange={(e) => setText(e.target.value)} /></div>
            <Button variant="secondary" disabled={busy || d.total === 0} onClick={() => selectAll.mutate()}>{selectAll.isPending ? "Selecting" : `Select All (${d.total.toLocaleString()})`}</Button>
            <Button variant="ghost" disabled={selected.size === 0} onClick={() => setSelected(new Set())}>Deselect All</Button>
          </div>
          <p className="mb-2 text-sm" aria-live="polite">Total detected empty folders: <strong>{d.total.toLocaleString()}</strong>{q && " (matching your search)"}. Selected: <strong>{selected.size.toLocaleString()}</strong>.</p>
          {d.items.length === 0 ? <EmptyState title="Nothing matches your search" /> : (
            <>
              <MobileList label="Empty folders">{d.items.map((i) => (
                <li key={i.id} className="py-2">
                  <label className="flex items-start gap-3">
                    <input type="checkbox" className="mt-1 shrink-0" aria-label={`Select ${i.path}`} checked={selected.has(i.id)} onChange={() => toggle(i.id)} />
                    <span className="min-w-0 flex-1 text-sm"><span className="block break-all font-medium">{i.filename}</span><span className="block break-all text-xs text-muted-foreground">{i.path}</span>
                      <span className="mt-1 block"><Badge tone={lastStatus.has(i.id) ? TONE[lastStatus.get(i.id)!.status] : "neutral"}>{lastStatus.get(i.id)?.status ?? "Detected empty"}</Badge></span></span>
                  </label>
                </li>))}</MobileList>
              <DesktopOnly><TableWrap>
                <thead><tr><Th><input type="checkbox" aria-label="Select all folders on this page" checked={allOnPage} onChange={() => setSelected((s) => { const n = new Set(s); pageIds.forEach((i) => allOnPage ? n.delete(i) : n.add(i)); return n; })} /></Th><Th>Folder name</Th><Th>Full path</Th><Th>Status</Th></tr></thead>
                <tbody className="divide-y divide-border">{d.items.map((i) => (
                  <tr key={i.id}>
                    <Td><input type="checkbox" aria-label={`Select ${i.path}`} checked={selected.has(i.id)} onChange={() => toggle(i.id)} /></Td>
                    <Td className="break-all font-medium">{i.filename}</Td><Td className="break-all text-xs text-muted-foreground">{i.path}</Td>
                    <Td><Badge tone={lastStatus.has(i.id) ? TONE[lastStatus.get(i.id)!.status] : "neutral"}>{lastStatus.get(i.id)?.status ?? "Detected empty"}</Badge></Td>
                  </tr>))}</tbody>
              </TableWrap></DesktopOnly>
            </>
          )}
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-sm">
            <span>Page {page + 1} of {pages}</span>
            <div className="flex gap-2"><Button variant="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button><Button variant="secondary" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</Button></div>
          </div>
          <Card className="sticky bottom-[max(0.5rem,env(safe-area-inset-bottom))] z-10 mt-4 flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
            <span aria-live="polite" className="min-w-0 flex-1 basis-40">{selected.size} selected. Nothing is deleted until you confirm.</span>
            <Button variant="danger" className="w-full sm:w-auto" disabled={selected.size === 0 || busy || scanId == null} onClick={() => previewM.mutate()}>{previewM.isPending ? "Checking folders" : "Delete Selected"}</Button>
          </Card>
          {previewM.isError && <p role="alert" className="mt-2 text-sm text-destructive">{(previewM.error as Error).message}</p>}
        </>
      )}
      <Modal open={preview != null} onClose={() => !deleteM.isPending && setPreview(null)} title="Confirm Empty Folder Deletion">
        {preview && (<div className="space-y-3 text-sm">
          <p><strong>{preview.count}</strong> folder{preview.count === 1 ? "" : "s"} selected. {preview.will_delete} can be deleted{preview.skipped + preview.failed > 0 && `; ${preview.skipped + preview.failed} will be skipped (checked just now)`}.</p>
          <ul className="max-h-60 space-y-1 overflow-auto rounded border border-border p-2">{preview.items.map((i) => (
            <li key={i.id} className="break-all"><Badge tone={i.status === "ready" ? "success" : "warning"}>{i.status === "ready" ? "Will delete" : "Skipped"}</Badge> {i.path}{i.status !== "ready" && <span className="text-muted-foreground"> ({i.message})</span>}</li>))}</ul>
          <p role="alert" className="rounded border border-destructive/40 p-2 text-destructive"><strong>Permanent deletion.</strong> Empty folders are removed for good and do not go to the Recycle Bin. Only completely empty folders are deleted; each one is checked again immediately before removal. Files are never deleted.</p>
          <label className="flex items-start gap-3"><input type="checkbox" className="mt-0.5 shrink-0" checked={ack} onChange={(e) => setAck(e.target.checked)} />I understand these folders will be permanently deleted.</label>
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end [&>button]:w-full sm:[&>button]:w-auto"><Button variant="secondary" disabled={deleteM.isPending} onClick={() => setPreview(null)}>Cancel</Button><Button variant="danger" disabled={!ack || preview.will_delete === 0 || deleteM.isPending} onClick={() => deleteM.mutate()}>{deleteM.isPending ? "Deleting" : "Confirm Delete"}</Button></div>
        </div>)}
      </Modal>
    </>
  );
}
