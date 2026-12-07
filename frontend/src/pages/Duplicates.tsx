import { useState } from "react";
import { toast } from "sonner";
import { Link } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";
import type { ConfirmOut, Group, PreviewOut } from "../types/api";
import { Badge, Button, Card, DesktopOnly, EmptyState, ErrorState, FIELD, Loading, MobileList, Modal, PageHeader, TableWrap, Td, Th } from "../components/common";
import { formatBytes, formatDate, shortHash } from "../utils/format";
import CrossFolderPanel from "../components/CrossFolderPanel";
import FileIcon from "../components/FileIcon";
import { folderName, folderPath } from "../utils/files";

const PAGE = 10;

function CompareModal({ groupId, onClose }: { groupId: number | null; onClose: () => void }) {
  const q = useQuery({ queryKey: ["group", groupId], queryFn: () => api.group(groupId!), enabled: groupId != null });
  const g = q.data;
  const rows: [string, (f: Group["files"][number]) => string][] = [
    ["Name", (f) => f.filename], ["Path", (f) => f.file_path], ["Size", (f) => formatBytes(f.file_size)], ["Type", (f) => f.extension || "(none)"],
    ["Modified", (f) => formatDate(f.modified_at)], ["SHA-256", (f) => f.sha256_hash], ["Still on disk", (f) => (f.exists_on_disk ? "Yes" : "No")], ["Suggested", (f) => (f.suggested_keep ? "Keep" : "Duplicate")],
  ];
  return (
    <Modal open={groupId != null} onClose={onClose} title="Compare files">
      {q.isPending ? <Loading /> : q.isError ? <ErrorState error={q.error} /> : g && (
        <>
        <div className="space-y-3 md:hidden">
          {g.files.map((f) => (
            <Card key={f.file_id} className="p-3"><p className="mb-2 flex items-center justify-between gap-2 text-sm font-medium">Copy {f.file_id}{f.suggested_keep ? <Badge tone="success">Keep</Badge> : <Badge>Duplicate</Badge>}</p>
              <dl className="space-y-1.5 text-sm">{rows.filter(([l]) => l !== "Suggested").map(([label, fn]) => <div key={label}><dt className="text-xs text-muted-foreground">{label}</dt><dd className="break-all">{fn(f)}</dd></div>)}</dl></Card>
          ))}
        </div>
        <div className="hidden md:block"><TableWrap><thead><tr><Th /> {g.files.map((f) => <Th key={f.file_id}>Copy {f.file_id}</Th>)}</tr></thead>
          <tbody className="divide-y divide-border">{rows.map(([label, fn]) => <tr key={label}><th scope="row" className="px-3 py-2 text-left font-medium text-muted-foreground">{label}</th>{g.files.map((f) => <Td key={f.file_id} className="break-all">{fn(f)}</Td>)}</tr>)}</tbody></TableWrap></div>
        </>
      )}
    </Modal>
  );
}

export default function Duplicates() {
  const qc = useQueryClient();
  const [page, setPage] = useState(0), [ext, setExt] = useState(""), [filter, setFilter] = useState("");
  const [selected, setSelected] = useState<Map<number, number>>(new Map());
  const [compareId, setCompareId] = useState<number | null>(null);
  const [preview, setPreview] = useState<PreviewOut | null>(null), [result, setResult] = useState<ConfirmOut | null>(null), [ack, setAck] = useState(false);
  const q = useQuery({ queryKey: ["duplicates", page, ext], queryFn: () => api.duplicates(PAGE, page * PAGE, ext.replace(/^\./, "") || undefined) });
  const scanId = q.data?.scan_id ?? null;
  const ids = [...selected.keys()];
  const total = [...selected.values()].reduce((a, b) => a + b, 0);
  const previewM = useMutation({ mutationFn: () => api.preview({ scan_id: scanId!, file_ids: ids }), onSuccess: (p) => { setPreview(p); setAck(false); } });
  const confirmM = useMutation({
    mutationFn: () => api.confirm({ scan_id: scanId!, file_ids: ids }),
    onSuccess: (r) => {
      setResult(r); setPreview(null);
      if (r.failed === 0) toast.success(`${r.succeeded} file(s) moved to the Recycle Bin`);
      else toast.warning(`${r.succeeded} moved, ${r.failed} skipped`, { description: "Changed or locked files are never removed." });
      setSelected((m) => { const n = new Map(m); r.results.filter((x) => x.success).forEach((x) => n.delete(x.file_id)); return n; });
      for (const k of ["duplicates", "dashboard", "scans"]) qc.invalidateQueries({ queryKey: [k] });
    },
  });
  const toggle = (id: number, size: number) => setSelected((m) => { const n = new Map(m); n.has(id) ? n.delete(id) : n.set(id, size); return n; });
  const selectSuggested = () => setSelected((m) => { const n = new Map(m); q.data?.items.forEach((g) => g.files.forEach((f) => { if (!f.suggested_keep) n.set(f.file_id, f.file_size); })); return n; });

  if (q.isPending) return <Loading label="Loading duplicate groups" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const items = q.data.items.filter((g) => !filter || g.files.some((f) => f.file_path.toLowerCase().includes(filter.toLowerCase())));
  const pages = Math.max(1, Math.ceil(q.data.total / PAGE));
  const input = FIELD;
  return (
    <>
      <PageHeader title="Duplicate Results"><Button variant="secondary" onClick={() => q.refetch()} disabled={q.isFetching} aria-label="Refresh duplicates"><RefreshCw className={`h-4 w-4 ${q.isFetching ? "animate-spin motion-reduce:animate-none" : ""}`} aria-hidden />Refresh</Button></PageHeader>
      <CrossFolderPanel />
      {result && (
        <Card className="mb-4 p-4 text-sm" >
          <p role="status" className="font-medium">{result.succeeded} moved to the Recycle Bin, {result.failed} not moved.</p>
          {result.results.filter((r) => !r.success).map((r) => <p key={r.file_id} className="break-all text-destructive">{r.file_path}: {r.message}</p>)}
          <p className="mt-1 text-muted-foreground">Check the Recycle Bin to restore files. Recovery is not guaranteed on network or some external drives.</p>
        </Card>
      )}
      {q.data.total === 0 && !ext ? (
        <EmptyState title="No exact duplicates to show" action={<Link to="/scan" className="text-sm text-primary underline">Run a scan</Link>}>Only files whose complete bytes are identical (same SHA-256) appear here. Similar, edited, resized or re-compressed files are never shown as duplicates.</EmptyState>
      ) : (
        <>
          <div className="mb-3 grid gap-3 sm:flex sm:flex-wrap sm:items-end [&>button]:w-full sm:[&>button]:w-auto">
            <div><label htmlFor="ext" className="mb-1 block text-xs text-muted-foreground">Extension (server filter)</label><input id="ext" className={input} value={ext} onChange={(e) => { setExt(e.target.value); setPage(0); }} placeholder="pdf" /></div>
            <div><label htmlFor="flt" className="mb-1 block text-xs text-muted-foreground">Search paths on this page</label><input id="flt" className={input} value={filter} onChange={(e) => setFilter(e.target.value)} /></div>
            <Button variant="secondary" onClick={selectSuggested}><span className="sm:hidden">Select all non-keep copies</span><span className="hidden sm:inline">Select all non-keep copies on this page</span></Button>
            {selected.size > 0 && <Button variant="ghost" onClick={() => setSelected(new Map())}>Clear selection</Button>}
          </div>
          <div className="space-y-3">
            {items.map((g) => (
              <Card key={g.id} className="p-3">
                <div className="mb-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                  <Badge tone="warning">EXACT DUPLICATE</Badge>
                  <strong>Group {g.id}</strong><Badge>{g.duplicate_count} identical copies</Badge><span>{formatBytes(g.file_size)} each</span><span className="text-muted-foreground">Recoverable {formatBytes(g.recoverable_bytes)}</span>
                  <Button variant="secondary" className="ml-auto" onClick={() => setCompareId(g.id)}>Compare</Button>
                </div>
                <p className="mb-2 break-all font-mono text-xs text-muted-foreground">SHA-256: {g.sha256_hash}</p>
                <MobileList label={`Files in group ${g.id}`}>{g.files.map((f) => (
                  <li key={f.file_id} className="py-2">
                    <label className="flex items-start gap-3">
                      <input type="checkbox" className="mt-1 shrink-0" aria-label={`Select ${f.file_path}`} disabled={f.suggested_keep} checked={selected.has(f.file_id)} onChange={() => toggle(f.file_id, f.file_size)} />
                      <span className="min-w-0 flex-1 text-sm">
                        <span className="flex items-center gap-2 break-all font-medium"><FileIcon extension={f.extension} />{f.filename}</span>
                        <span className="block text-xs text-muted-foreground">Folder: <strong>{folderName(f.file_path) || "-"}</strong> · {formatBytes(f.file_size)}</span>
                        <span className="block break-all text-xs text-muted-foreground">{f.file_path}</span>
                        <span className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">{formatDate(f.modified_at)} {f.suggested_keep ? <Badge tone="success">Suggested keep</Badge> : <Badge>Duplicate</Badge>}</span>
                      </span>
                    </label>
                  </li>))}</MobileList>
                <DesktopOnly><TableWrap><thead><tr><Th>Select</Th><Th>File, folder and full path</Th><Th>Modified</Th><Th>Status</Th></tr></thead>
                  <tbody className="divide-y divide-border">{g.files.map((f) => (
                    <tr key={f.file_id}>
                      <Td><input type="checkbox" aria-label={`Select ${f.file_path}`} disabled={f.suggested_keep} checked={selected.has(f.file_id)} onChange={() => toggle(f.file_id, f.file_size)} /></Td>
                      <Td className="break-all"><div className="flex items-center gap-2 font-medium"><FileIcon extension={f.extension} />{f.filename}</div><div className="text-xs text-muted-foreground">Folder: <strong>{folderName(f.file_path) || "-"}</strong> · {formatBytes(f.file_size)}</div><div className="text-xs text-muted-foreground" title={folderPath(f.file_path)}>{f.file_path}</div></Td>
                      <Td>{formatDate(f.modified_at)}</Td>
                      <Td>{f.suggested_keep ? <Badge tone="success">Suggested keep</Badge> : <Badge>Duplicate</Badge>}</Td>
                    </tr>))}</tbody></TableWrap></DesktopOnly>
              </Card>
            ))}
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-sm">
            <span>Page {page + 1} of {pages} ({q.data.total} groups)</span>
            <div className="flex gap-2"><Button variant="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button><Button variant="secondary" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</Button></div>
          </div>
          <Card className="sticky bottom-[max(0.5rem,env(safe-area-inset-bottom))] z-10 mt-4 flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
            <span aria-live="polite" className="min-w-0 flex-1 basis-40">{selected.size} selected, {formatBytes(total)} would be moved to the Recycle Bin</span>
            <Button className="w-full sm:w-auto" disabled={selected.size === 0 || previewM.isPending || scanId == null} onClick={() => previewM.mutate()}>Review deletion</Button>
          </Card>
          {previewM.isError && <p role="alert" className="mt-2 text-sm text-destructive">{(previewM.error as Error).message}</p>}
        </>
      )}
      <CompareModal groupId={compareId} onClose={() => setCompareId(null)} />
      <Modal open={preview != null} onClose={() => setPreview(null)} title="Confirm move to Recycle Bin">
        {preview && (<div className="space-y-3 text-sm">
          <p>{preview.count} files, {formatBytes(preview.total_bytes)}. Each file is re-checked against its original SHA-256 immediately before it is moved. Changed or locked files are skipped. The last remaining identical copy is never removed: if the copies you keep have disappeared or changed since the scan, the move is refused.</p>
          <ul className="max-h-60 overflow-auto rounded border border-border p-2">{preview.files.map((f) => <li key={f.file_id} className="break-all">{f.file_path}</li>)}</ul>
          <label className="flex items-start gap-3"><input type="checkbox" className="mt-0.5 shrink-0" checked={ack} onChange={(e) => setAck(e.target.checked)} />I understand these files will be moved to the Windows Recycle Bin. Nothing is permanently deleted by ARS Scan Detector.</label>
          {confirmM.isError && <p role="alert" className="text-destructive">{(confirmM.error as Error).message}</p>}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end [&>button]:w-full sm:[&>button]:w-auto"><Button variant="secondary" onClick={() => setPreview(null)}>Cancel</Button><Button variant="danger" disabled={!ack || confirmM.isPending} onClick={() => confirmM.mutate()}>Move to Recycle Bin</Button></div>
        </div>)}
      </Modal>
    </>
  );
}
