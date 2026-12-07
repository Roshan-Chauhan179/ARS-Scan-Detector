import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../services/api";
import { Button, Card, DesktopOnly, EmptyState, ErrorState, FIELD, Loading, MobileList, Modal, PageHeader, StatusBadge, TableWrap, Td, Th } from "../components/common";
import { durationSeconds, formatBytes, formatDate, formatDuration } from "../utils/format";

const PAGE = 15;
export default function History() {
  const [page, setPage] = useState(0), [status, setStatus] = useState(""), [sort, setSort] = useState("date"), [errId, setErrId] = useState<number | null>(null);
  const q = useQuery({ queryKey: ["scans", page, status], queryFn: () => api.scans(PAGE, page * PAGE, status || undefined) });
  const errs = useQuery({ queryKey: ["scan-errors", errId], queryFn: () => api.scanErrors(errId!), enabled: errId != null });
  if (q.isPending) return <Loading label="Loading history" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const rows = [...q.data.items].sort((a, b) => sort === "files" ? b.total_files - a.total_files : sort === "groups" ? b.duplicate_groups - a.duplicate_groups : b.id - a.id);
  const pages = Math.max(1, Math.ceil(q.data.total / PAGE));
  const sel = FIELD;
  return (
    <>
      <PageHeader title="Scan History" />
      <div className="mb-3 grid gap-3 text-sm sm:flex sm:flex-wrap">
        <label className="block">Status <select className={sel} value={status} onChange={(e) => { setStatus(e.target.value); setPage(0); }}><option value="">All</option><option value="completed">Completed</option><option value="running">Running</option><option value="cancelled">Cancelled</option><option value="failed">Failed</option></select></label>
        <label className="block">Sort this page by <select className={sel} value={sort} onChange={(e) => setSort(e.target.value)}><option value="date">Newest</option><option value="files">Files scanned</option><option value="groups">Duplicate groups</option></select></label>
      </div>
      {q.data.total === 0 ? <EmptyState title="No scans recorded">Completed, cancelled and failed scans are listed here.</EmptyState> : (
        <Card className="p-2">
          <MobileList label="Scan history">{rows.map((s) => (
            <li key={s.id} className="space-y-1 px-1 py-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-medium">Scan #{s.id}</span><StatusBadge status={s.scan_status} /></div>
              <p className="break-all text-muted-foreground">{s.root_folder}</p>
              <p className="text-xs text-muted-foreground">{formatDate(s.created_at)} · {formatDuration(durationSeconds(s.started_at, s.completed_at))}</p>
              <p className="text-xs">{s.total_files.toLocaleString()} files · {s.duplicate_groups} groups · {formatBytes(s.recoverable_bytes)} recoverable</p>
              <Button variant="secondary" size="sm" onClick={() => setErrId(s.id)}>Errors</Button>
            </li>))}</MobileList>
          <DesktopOnly><TableWrap><thead><tr><Th>Date</Th><Th>Folder</Th><Th>Duration</Th><Th>Files</Th><Th>Groups</Th><Th>Recoverable</Th><Th>Status</Th><Th>Details</Th></tr></thead>
            <tbody className="divide-y divide-border">{rows.map((s) => (
              <tr key={s.id}><Td>{formatDate(s.created_at)}</Td><Td className="break-all">{s.root_folder}</Td><Td>{formatDuration(durationSeconds(s.started_at, s.completed_at))}</Td><Td>{s.total_files}</Td><Td>{s.duplicate_groups}</Td><Td>{formatBytes(s.recoverable_bytes)}</Td><Td><StatusBadge status={s.scan_status} /></Td><Td><Button variant="ghost" onClick={() => setErrId(s.id)}>Errors</Button></Td></tr>
            ))}</tbody></TableWrap></DesktopOnly>
        </Card>
      )}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-sm"><span>Page {page + 1} of {pages}</span><div className="flex gap-2"><Button variant="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button><Button variant="secondary" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</Button></div></div>
      <Modal open={errId != null} onClose={() => setErrId(null)} title={`Errors for scan #${errId ?? ""}`}>
        {errs.isPending ? <Loading /> : errs.isError ? <ErrorState error={errs.error} /> : errs.data.length === 0 ? <p className="text-sm text-muted-foreground">No errors were recorded.</p> :
          <ul className="space-y-1 text-sm">{errs.data.map((e, i) => <li key={i} className="break-all"><span className="text-muted-foreground">{e.file_path}</span>: {e.error_message}</li>)}</ul>}
      </Modal>
    </>
  );
}
