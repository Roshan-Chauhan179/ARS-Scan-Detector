import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Link } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";
import type { CleanupConfirmOut, CleanupKind, CleanupPreview } from "../types/api";
import { Badge, Button, Card, DesktopOnly, EmptyState, ErrorState, FIELD, Loading, MobileList, Modal, PageHeader, TableWrap, Td, Th } from "../components/common";
import { formatBytes, formatDate } from "../utils/format";

const PAGE = 25;
const COPY: Record<CleanupKind, { title: string; empty: string; blurb: string; what: string }> = {
  large: { title: "Large Files", what: "large files", empty: "No large files were found in the latest scan.",
    blurb: "Files at or above the size threshold chosen when the scan was started. Review them yourself: ARS never assumes a large file is unwanted." },
  junk: { title: "Junk Files", what: "junk files", empty: "No temporary or junk files were found in the latest scan.",
    blurb: "Matched by file name only: temporary files (.tmp), unfinished downloads, editor and Office lock files, backup copies (.bak, .old) and thumbnail caches. Contents are never read." },
  empty_folder: { title: "Empty Folders", what: "empty folders", empty: "No empty folders were found in the latest scan.",
    blurb: "Folders that contain no files at all, including folders holding only other empty folders. The folders you scanned are never listed themselves." },
};

export default function Cleanup({ kind }: { kind: CleanupKind }) {
  const qc = useQueryClient(), copy = COPY[kind];
  const [page, setPage] = useState(0), [text, setText] = useState(""), [q, setQ] = useState(""), [sort, setSort] = useState("size");
  const [selected, setSelected] = useState<Map<number, number>>(new Map());
  const [preview, setPreview] = useState<CleanupPreview | null>(null), [ack, setAck] = useState(false), [result, setResult] = useState<CleanupConfirmOut | null>(null);

  // Switching between the three pages reuses this component: start from a clean state.
  useEffect(() => { setPage(0); setText(""); setQ(""); setSort(kind === "empty_folder" ? "path" : "size"); setSelected(new Map()); setPreview(null); setResult(null); }, [kind]);
  useEffect(() => { const t = setTimeout(() => { setQ(text.trim()); setPage(0); }, 300); return () => clearTimeout(t); }, [text]);

  const summary = useQuery({ queryKey: ["cleanup-summary"], queryFn: () => api.cleanupSummary() });
  const list = useQuery({ queryKey: ["cleanup", kind, page, q, sort], queryFn: () => api.cleanupItems(kind, PAGE, page * PAGE, q || undefined, sort), placeholderData: (p) => p });
  const scanId = list.data?.scan_id ?? null;
  const ids = [...selected.keys()], bytes = [...selected.values()].reduce((a, b) => a + b, 0);

  const previewM = useMutation({ mutationFn: () => api.cleanupPreview({ scan_id: scanId!, item_ids: ids }), onSuccess: (p) => { setPreview(p); setAck(false); } });
  const confirmM = useMutation({
    mutationFn: () => api.cleanupConfirm({ scan_id: scanId!, item_ids: ids }),
    onSuccess: (r) => {
      setResult(r); setPreview(null);
      if (r.failed === 0) toast.success(`${r.succeeded} item(s) moved to the Recycle Bin`);
      else toast.warning(`${r.succeeded} moved, ${r.failed} skipped`, { description: "Items that changed or are locked are never removed." });
      setSelected((m) => { const n = new Map(m); r.results.filter((x) => x.success).forEach((x) => n.delete(x.id)); return n; });
      for (const k of ["cleanup", "cleanup-summary", "dashboard", "duplicates", "scans", "history"]) qc.invalidateQueries({ queryKey: [k] });
    },
  });
  const toggle = (id: number, size: number) => setSelected((m) => { const n = new Map(m); n.has(id) ? n.delete(id) : n.set(id, size); return n; });
  const selectPage = () => setSelected((m) => { const n = new Map(m); list.data?.items.forEach((i) => n.set(i.id, i.size)); return n; });

  if (list.isPending) return <Loading label={`Loading ${copy.what}`} />;
  if (list.isError) return <ErrorState error={list.error} onRetry={() => list.refetch()} />;
  const d = list.data, pages = Math.max(1, Math.ceil(d.total / PAGE));
  const noScan = d.scan_id == null;
  const input = FIELD;
  const refresh = () => { list.refetch(); summary.refetch(); };
  const sm = summary.data;
  return (
    <>
      <PageHeader title={copy.title}>
        <Button variant="secondary" onClick={refresh} disabled={list.isFetching} aria-label={`Refresh ${copy.what}`}><RefreshCw className={`h-4 w-4 ${list.isFetching ? "animate-spin motion-reduce:animate-none" : ""}`} aria-hidden />Refresh</Button>
      </PageHeader>
      <p className="mb-3 text-sm text-muted-foreground">{copy.blurb}{kind === "large" && sm && ` Current threshold: ${formatBytes(sm.large_threshold_bytes)}.`}</p>
      {result && (
        <Card className="mb-4 p-4 text-sm">
          <p role="status" className="font-medium">{result.succeeded} moved to the Recycle Bin, {result.failed} not moved.</p>
          {result.results.filter((r) => !r.success).map((r) => <p key={r.id} className="break-all text-destructive">{r.path}: {r.message}</p>)}
          <p className="mt-1 text-muted-foreground">Open the Recycle Bin to restore anything. Recovery is not guaranteed on network or some external drives.</p>
        </Card>
      )}
      {noScan ? (
        <EmptyState title="No completed scan yet" action={<Link to="/scan" className="text-sm text-primary underline">Run a scan</Link>}>Choose folders to scan first. Nothing is searched until you select a folder.</EmptyState>
      ) : d.total === 0 && !q ? (
        <EmptyState title={copy.empty} action={<Link to="/scan" className="text-sm text-primary underline">Scan another folder</Link>}>Results come from scan #{d.scan_id} only.</EmptyState>
      ) : (
        <>
          <div className="mb-3 grid gap-3 sm:flex sm:flex-wrap sm:items-end [&>button]:w-full sm:[&>button]:w-auto">
            <div><label htmlFor="cq" className="mb-1 block text-xs text-muted-foreground">Search paths</label><input id="cq" className={input} value={text} onChange={(e) => setText(e.target.value)} /></div>
            <div><label htmlFor="cs" className="mb-1 block text-xs text-muted-foreground">Sort by</label>
              <select id="cs" className={input} value={sort} onChange={(e) => { setSort(e.target.value); setPage(0); }}>
                {kind !== "empty_folder" && <option value="size">Size (largest first)</option>}<option value="name">Name</option><option value="path">Path</option></select></div>
            <Button variant="secondary" onClick={selectPage} disabled={d.items.length === 0}>Select all on this page</Button>
            {selected.size > 0 && <Button variant="ghost" onClick={() => setSelected(new Map())}>Clear selection</Button>}
          </div>
          <p className="mb-2 text-sm" aria-live="polite">{d.total.toLocaleString()} {copy.what}{kind !== "empty_folder" && `, ${formatBytes(d.total_bytes)} in total`}{q && " match your search"}.</p>
          {d.items.length === 0 ? <EmptyState title="Nothing matches your search" /> : (
            <>
            <MobileList label={copy.title}>{d.items.map((i) => (
              <li key={i.id} className="py-2">
                <label className="flex items-start gap-3">
                  <input type="checkbox" className="mt-1 shrink-0" aria-label={`Select ${i.path}`} checked={selected.has(i.id)} onChange={() => toggle(i.id, i.size)} />
                  <span className="min-w-0 flex-1 text-sm">
                    <span className="block break-all font-medium">{i.filename}</span>
                    <span className="block break-all text-xs text-muted-foreground">{i.path}</span>
                    <span className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">{kind !== "empty_folder" && <span>{formatBytes(i.size)}</span>}<span>{formatDate(i.modified_at)}</span><Badge>{i.reason}</Badge></span>
                  </span>
                </label>
              </li>))}</MobileList>
            <DesktopOnly><TableWrap>
              <thead><tr><Th>Select</Th><Th>{kind === "empty_folder" ? "Folder" : "File"}</Th>{kind !== "empty_folder" && <Th>Size</Th>}<Th>Modified</Th><Th>Why listed</Th></tr></thead>
              <tbody className="divide-y divide-border">{d.items.map((i) => (
                <tr key={i.id}>
                  <Td><input type="checkbox" aria-label={`Select ${i.path}`} checked={selected.has(i.id)} onChange={() => toggle(i.id, i.size)} /></Td>
                  <Td className="break-all"><div className="font-medium">{i.filename}</div><div className="text-xs text-muted-foreground">{i.path}</div></Td>
                  {kind !== "empty_folder" && <Td>{formatBytes(i.size)}</Td>}
                  <Td>{formatDate(i.modified_at)}</Td><Td><Badge>{i.reason}</Badge></Td>
                </tr>))}</tbody>
            </TableWrap></DesktopOnly>
            </>
          )}
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-sm">
            <span>Page {page + 1} of {pages}</span>
            <div className="flex gap-2"><Button variant="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button><Button variant="secondary" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</Button></div>
          </div>
          <Card className="sticky bottom-[max(0.5rem,env(safe-area-inset-bottom))] z-10 mt-4 flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
            <span aria-live="polite" className="min-w-0 flex-1 basis-40">{selected.size} selected{kind !== "empty_folder" && `, ${formatBytes(bytes)}`}. Nothing is moved until you review and confirm.</span>
            <Button className="w-full sm:w-auto" disabled={selected.size === 0 || previewM.isPending || scanId == null} onClick={() => previewM.mutate()}>Review before moving</Button>
          </Card>
          {previewM.isError && <p role="alert" className="mt-2 text-sm text-destructive">{(previewM.error as Error).message}</p>}
        </>
      )}
      <Modal open={preview != null} onClose={() => setPreview(null)} title="Confirm move to Recycle Bin">
        {preview && (<div className="space-y-3 text-sm">
          <p>{preview.will_move} of {preview.count} selected will be moved{preview.total_bytes > 0 && ` (${formatBytes(preview.total_bytes)})`}. Each item is re-checked on disk right before it is moved.{preview.skipped > 0 && ` ${preview.skipped} will be skipped.`}</p>
          <ul className="max-h-60 space-y-1 overflow-auto rounded border border-border p-2">{preview.items.map((i) => (
            <li key={i.id} className="break-all">{i.will_move ? <Badge tone="success">Will move</Badge> : <Badge tone="warning">Skipped</Badge>} {i.path}{i.problem && <span className="text-muted-foreground"> ({i.problem})</span>}</li>))}</ul>
          <label className="flex items-start gap-3"><input type="checkbox" className="mt-0.5 shrink-0" checked={ack} onChange={(e) => setAck(e.target.checked)} />I understand these items will be moved to the Windows Recycle Bin. Nothing is permanently deleted by ARS Scan Detector.</label>
          {confirmM.isError && <p role="alert" className="text-destructive">{(confirmM.error as Error).message}</p>}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end [&>button]:w-full sm:[&>button]:w-auto"><Button variant="secondary" onClick={() => setPreview(null)}>Cancel</Button><Button variant="danger" disabled={!ack || preview.will_move === 0 || confirmM.isPending} onClick={() => confirmM.mutate()}>Move to Recycle Bin</Button></div>
        </div>)}
      </Modal>
    </>
  );
}
