import { Link } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, Line, LineChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../services/api";
import { Button, Card, DesktopOnly, EmptyState, ErrorState, Loading, MobileList, PageHeader, StatusBadge, Td, TableWrap, Th } from "../components/common";
import { useIsMobile } from "../hooks/useMediaQuery";
import CompatNotice from "../components/CompatNotice";
import { durationSeconds, formatBytes, formatDate, formatDuration } from "../utils/format";

function Stat({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return <Card className="min-w-0 p-3 sm:p-4"><p className="text-xs text-muted-foreground sm:text-sm">{label}</p><p className="mt-1 text-xl font-semibold sm:text-2xl">{value}</p>{hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}</Card>;
}

export default function Dashboard() {
  const mobile = useIsMobile();
  const yw = mobile ? 44 : 64; // y-axis label gutter: narrower on phones so the plot area keeps its width
  const q = useQuery({ queryKey: ["dashboard"], queryFn: api.dashboard, refetchInterval: 10000 });
  if (q.isPending) return <Loading label="Loading dashboard" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data, s = d.latest_scan;
  const refresh = <Button variant="secondary" onClick={() => q.refetch()} disabled={q.isFetching} aria-label="Refresh dashboard"><RefreshCw className={`h-4 w-4 ${q.isFetching ? "animate-spin motion-reduce:animate-none" : ""}`} aria-hidden />Refresh</Button>;
  const action = <Link to="/scan" className="inline-flex min-h-9 items-center justify-center rounded-md bg-primary px-3 py-2 text-sm font-medium text-primary-foreground hover:bg-[var(--primary-hover)]">Start new scan</Link>;
  return (
    <>
      <PageHeader title="Dashboard">{refresh}{action}</PageHeader>
      <CompatNotice compact />
      {!d.has_data || !s ? (
        <EmptyState title="No completed scans yet" action={action}>Run a scan on a folder to see duplicate statistics here. Nothing is shown until real scan data exists.</EmptyState>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-5 [&>*:last-child:nth-child(odd)]:col-span-2 xl:[&>*:last-child:nth-child(odd)]:col-span-1">
            <Stat label="Files scanned" value={s.total_files.toLocaleString()} hint="Latest completed scan" />
            <Stat label="Storage scanned" value={formatBytes(d.totals.total_bytes_latest)} hint={d.storage_by_type.length === 0 ? "Per-type data not recorded for this scan" : undefined} />
            <Stat label="Duplicate groups" value={s.duplicate_groups.toLocaleString()} />
            <Stat label="Extra duplicate copies" value={s.duplicate_files.toLocaleString()} />
            <Stat label="Potential space recovery" value={formatBytes(s.recoverable_bytes)} hint="If every extra copy were removed" />
          </div>
          <div className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-3 sm:gap-4">
            <Link to="/large-files" className="block"><Stat label="Large files" value={d.cleanup.large.count.toLocaleString()} hint={`${formatBytes(d.cleanup.large.bytes)} in the latest scan`} /></Link>
            <Link to="/junk-files" className="block"><Stat label="Junk files" value={d.cleanup.junk.count.toLocaleString()} hint={`${formatBytes(d.cleanup.junk.bytes)} in the latest scan`} /></Link>
            <Link to="/empty-folders" className="block"><Stat label="Empty folders" value={d.cleanup.empty_folder.count.toLocaleString()} hint="In the latest scan" /></Link>
          </div>
          <div className="grid gap-4 xl:grid-cols-3">
            <Card className="min-w-0 p-3 sm:p-4 xl:col-span-2">
              <h3 className="mb-3 font-medium">Duplicate files by type (latest scan)</h3>
              {d.file_type_distribution.length === 0 ? <p className="text-sm text-muted-foreground">No duplicate files remain in the latest scan.</p> : (
                <div role="img" aria-label="Bar chart of duplicate file counts by extension">
                  <ResponsiveContainer width="100%" height={mobile ? 220 : 260}>
                    <BarChart data={d.file_type_distribution} margin={{ left: 0, right: 8 }}>
                      <CartesianGrid stroke="var(--border)" vertical={false} />
                      <XAxis dataKey="extension" interval="preserveStartEnd" minTickGap={8} tick={{ fill: "var(--text-muted)", fontSize: mobile ? 11 : 12 }} />
                      <YAxis width={yw} allowDecimals={false} tick={{ fill: "var(--text-muted)", fontSize: mobile ? 11 : 12 }} />
                      <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", color: "var(--text)" }} formatter={(v: number) => [v, "Files"]} />
                      <Bar dataKey="file_count" fill="var(--primary)" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
            <Card className="min-w-0 p-3 text-sm sm:p-4">
              <h3 className="mb-3 font-medium">Last scan</h3>
              <dl className="space-y-2">
                <div><dt className="text-muted-foreground">{s.root_folders.length > 1 ? "Folders" : "Folder"}</dt><dd className="break-all">{s.root_folders.join(", ")}</dd></div>
                <div><dt className="text-muted-foreground">Completed</dt><dd>{formatDate(s.completed_at)}</dd></div>
                <div><dt className="text-muted-foreground">Duration</dt><dd>{formatDuration(durationSeconds(s.started_at, s.completed_at))}</dd></div>
                <div><dt className="text-muted-foreground">Moved to Recycle Bin (all time)</dt><dd>{d.totals.files_moved_to_recycle_bin} files, {formatBytes(d.totals.bytes_moved_to_recycle_bin)}</dd></div>
              </dl>
            </Card>
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            <Card className="min-w-0 p-3 sm:p-4">
              <h3 className="mb-3 font-medium">Scan activity (last 30 days)</h3>
              {d.scan_activity.length === 0 ? <p className="text-sm text-muted-foreground">No completed scans in the last 30 days.</p> : (
                <div role="img" aria-label="Line chart of files scanned per day over the last 30 days">
                  <ResponsiveContainer width="100%" height={mobile ? 200 : 220}>
                    <LineChart data={d.scan_activity} margin={{ left: 0, right: 8 }}>
                      <CartesianGrid stroke="var(--border)" vertical={false} />
                      <XAxis dataKey="date" interval="preserveStartEnd" minTickGap={mobile ? 24 : 12} tick={{ fill: "var(--text-muted)", fontSize: mobile ? 11 : 12 }} />
                      <YAxis width={yw} allowDecimals={false} tick={{ fill: "var(--text-muted)", fontSize: mobile ? 11 : 12 }} />
                      <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", color: "var(--text)" }} formatter={(v: number, n: string) => [v, n === "scans" ? "Scans" : "Files scanned"]} />
                      <Line dataKey="files_scanned" name="files_scanned" stroke="var(--primary)" dot />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
            <Card className="min-w-0 p-3 sm:p-4">
              <h3 className="mb-3 font-medium">Storage by file type (latest scan)</h3>
              {d.storage_by_type.length === 0 ? <p className="text-sm text-muted-foreground">Not available for this scan. Run a new scan to record per-type storage.</p> : (
                <div role="img" aria-label="Bar chart of storage used by file extension">
                  <ResponsiveContainer width="100%" height={mobile ? 200 : 220}>
                    <BarChart data={d.storage_by_type} margin={{ left: 0, right: 8 }}>
                      <CartesianGrid stroke="var(--border)" vertical={false} />
                      <XAxis dataKey="extension" interval="preserveStartEnd" minTickGap={8} tick={{ fill: "var(--text-muted)", fontSize: mobile ? 11 : 12 }} />
                      <YAxis width={yw + 8} tick={{ fill: "var(--text-muted)", fontSize: mobile ? 11 : 12 }} tickFormatter={formatBytes} />
                      <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", color: "var(--text)" }} formatter={(v: number) => [formatBytes(v), "Storage"]} />
                      <Bar dataKey="bytes" fill="var(--primary)" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
          </div>
          <Card className="min-w-0 p-3 text-sm sm:p-4">
            <h3 className="mb-3 font-medium">Recent activity</h3>
            {d.recent_activity.deletions.length === 0 && d.recent_activity.similarity_runs.length === 0 ? <p className="text-muted-foreground">No deletions or similarity runs yet.</p> : (
              <ul className="space-y-1">
                {d.recent_activity.similarity_runs.map((r) => <li key={`s${r.id}`} className="break-words">{formatDate(r.at)}: similarity run #{r.id} on scan #{r.scan_id} <StatusBadge status={r.status} /> {r.group_count} groups</li>)}
                {d.recent_activity.deletions.map((r, i) => <li key={`d${i}`} className="break-all">{formatDate(r.at)}: {r.status === "moved_to_recycle_bin" ? "moved to Recycle Bin" : "could not move"} {r.file_path} ({formatBytes(r.file_size)})</li>)}
              </ul>
            )}
          </Card>
          <Card className="min-w-0 p-3 sm:p-4">
            <h3 className="mb-3 font-medium">Recent scans</h3>
            <MobileList label="Recent scans">{d.recent_scans.map((r) => (
              <li key={r.id} className="space-y-1 py-2 text-sm"><div className="flex flex-wrap items-center justify-between gap-2"><span className="text-muted-foreground">{formatDate(r.created_at)}</span><StatusBadge status={r.scan_status} /></div><p className="break-all">{r.root_folders.join(", ")}</p><p className="text-xs text-muted-foreground">{r.total_files.toLocaleString()} files · {r.duplicate_groups} groups</p></li>))}</MobileList>
            <DesktopOnly><TableWrap>
              <thead><tr><Th>Folder</Th><Th>Date</Th><Th>Files</Th><Th>Groups</Th><Th>Status</Th></tr></thead>
              <tbody className="divide-y divide-border">{d.recent_scans.map((r) => (
                <tr key={r.id}><Td className="break-all">{r.root_folders.join(", ")}</Td><Td>{formatDate(r.created_at)}</Td><Td>{r.total_files}</Td><Td>{r.duplicate_groups}</Td><Td><StatusBadge status={r.scan_status} /></Td></tr>
              ))}</tbody>
            </TableWrap></DesktopOnly>
          </Card>
        </div>
      )}
    </>
  );
}
