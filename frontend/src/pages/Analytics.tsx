import type { ReactElement } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../services/api";
import { Card, EmptyState, ErrorState, Loading, PageHeader } from "../components/common";
import { formatBytes, formatDate, formatDuration } from "../utils/format";
import { useIsMobile } from "../hooks/useMediaQuery";

const axis = { fill: "var(--text-muted)", fontSize: 12 };
const yAxisWidth = (mobile: boolean, wide = false) => (mobile ? (wide ? 52 : 40) : wide ? 72 : 60);
const tip = { background: "var(--surface)", border: "1px solid var(--border)", color: "var(--text)" };

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return <Card className="min-w-0 p-3 sm:p-4"><p className="text-xs text-muted-foreground sm:text-sm">{label}</p><p className="mt-1 text-xl font-semibold sm:text-2xl">{value}</p>{hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}</Card>;
}
function Chart({ title, label, note, children }: { title: string; label: string; note?: string; children: ReactElement }) {
  const mobile = useIsMobile();
  return (
    <Card className="min-w-0 p-3 sm:p-4"><h3 className="mb-3 font-medium">{title}</h3>
      <div role="img" aria-label={label}><ResponsiveContainer width="100%" height={mobile ? 220 : 260}>{children}</ResponsiveContainer></div>
      {note && <p className="mt-2 text-xs text-muted-foreground">{note}</p>}
    </Card>
  );
}

export default function Analytics() {
  const mobile = useIsMobile();
  const xAxis = { tick: axis, interval: "preserveStartEnd" as const, minTickGap: mobile ? 16 : 8 };
  const overview = useQuery({ queryKey: ["analytics", "overview"], queryFn: () => api.analyticsOverview() });
  const types = useQuery({ queryKey: ["analytics", "types"], queryFn: () => api.analyticsFileTypes() });
  const hist = useQuery({ queryKey: ["analytics", "history"], queryFn: () => api.analyticsHistory(30) });
  if (overview.isPending || types.isPending || hist.isPending) return <Loading label="Loading analytics" />;
  for (const q of [overview, types, hist]) if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const o = overview.data!, t = types.data!, h = hist.data!.items;
  if (!o.has_data || !o.totals) return <><PageHeader title="Storage Analytics" /><EmptyState title="No completed scans">Analytics are calculated from completed scans. Nothing is shown until real scan data exists.</EmptyState></>;
  const tot = o.totals;
  const trend = h.map((p) => ({ name: `#${p.scan_id}`, files: p.files, groups: p.duplicate_groups, recoverable: p.recoverable_bytes, speed: p.files_per_second ?? 0, bytes: p.bytes }));
  const typeRows = t.items.map((i) => ({ ...i, label: i.extension }));
  return (
    <>
      <PageHeader title="Storage Analytics" />
      <p className="mb-4 text-sm text-muted-foreground">Latest completed scan: #{o.scan!.id} “{o.scan!.scan_name}”, {formatDate(o.scan!.completed_at)}. Folders: <span className="break-all">{o.scan!.root_folders.join(", ")}</span>.</p>
      <div className="mb-4 grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Stat label="Files scanned" value={tot.files.toLocaleString()} />
        <Stat label="Storage scanned" value={formatBytes(tot.bytes)} />
        <Stat label="Duplicate groups" value={tot.duplicate_groups.toLocaleString()} />
        <Stat label="Extra duplicate copies" value={tot.duplicate_files.toLocaleString()} hint={`${tot.duplicate_file_percent}% of scanned files`} />
        <Stat label="Potential savings" value={formatBytes(tot.recoverable_bytes)} hint={`${tot.recoverable_percent}% of scanned storage (keeps one copy of each)`} />
        <Stat label="Scan duration" value={formatDuration(tot.duration_seconds)} />
        <Stat label="Completed scans" value={String(o.lifetime.completed_scans)} hint={`${o.lifetime.total_files_scanned.toLocaleString()} files scanned in total`} />
        <Stat label="Average scan time" value={formatDuration(o.lifetime.average_scan_seconds)} />
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        {t.available ? (
          <>
            <Chart title="Storage by file type" label="Bar chart of storage used per file extension" note={`Top ${t.items.length} of ${t.total_types} types. Counts every scanned file, not just duplicates.`}>
              <BarChart data={typeRows}><CartesianGrid stroke="var(--border)" vertical={false} /><XAxis dataKey="label" {...xAxis} /><YAxis width={yAxisWidth(mobile, true)} tick={axis} tickFormatter={formatBytes} />
                <Tooltip contentStyle={tip} formatter={(v: number) => [formatBytes(v), "Storage"]} /><Bar dataKey="bytes" fill="var(--primary)" /></BarChart>
            </Chart>
            <Chart title="Duplicate storage by file type" label="Bar chart of removable duplicate storage per file extension" note="Space that removing every extra copy would free, per type.">
              <BarChart data={typeRows.filter((r) => r.duplicate_recoverable_bytes > 0)}><CartesianGrid stroke="var(--border)" vertical={false} /><XAxis dataKey="label" {...xAxis} /><YAxis width={yAxisWidth(mobile, true)} tick={axis} tickFormatter={formatBytes} />
                <Tooltip contentStyle={tip} formatter={(v: number) => [formatBytes(v), "Duplicate storage"]} /><Bar dataKey="duplicate_recoverable_bytes" fill="var(--brand)" /></BarChart>
            </Chart>
          </>
        ) : <Card className="p-4 text-sm lg:col-span-2"><h3 className="font-medium">File-type breakdown unavailable</h3><p className="text-muted-foreground">This scan was made before per-type statistics were recorded. Run a new scan to see storage by file type.</p></Card>}
        {trend.length > 1 ? (
          <>
            <Chart title="Duplicates over time" label="Line chart of duplicate groups and recoverable storage per scan" note="One point per completed scan, oldest first.">
              <LineChart data={trend}><CartesianGrid stroke="var(--border)" vertical={false} /><XAxis dataKey="name" {...xAxis} />
                <YAxis yAxisId="l" width={yAxisWidth(mobile)} allowDecimals={false} tick={axis} /><YAxis yAxisId="r" width={yAxisWidth(mobile, true)} orientation="right" tick={axis} tickFormatter={formatBytes} />
                <Tooltip contentStyle={tip} formatter={(v: number, n: string) => [n === "recoverable" ? formatBytes(v) : v, n === "recoverable" ? "Recoverable" : "Duplicate groups"]} /><Legend wrapperStyle={{ fontSize: mobile ? 11 : 12 }} />
                <Line yAxisId="l" dataKey="groups" name="Duplicate groups" stroke="var(--primary)" dot /><Line yAxisId="r" dataKey="recoverable" name="Recoverable" stroke="var(--brand)" dot /></LineChart>
            </Chart>
            <Chart title="Scan performance" label="Bar chart of files scanned per second for each scan" note="Files discovered divided by total scan time. Depends on disk speed and file sizes.">
              <BarChart data={trend}><CartesianGrid stroke="var(--border)" vertical={false} /><XAxis dataKey="name" {...xAxis} /><YAxis width={yAxisWidth(mobile)} tick={axis} />
                <Tooltip contentStyle={tip} formatter={(v: number) => [`${v} files/s`, "Speed"]} /><Bar dataKey="speed" fill="var(--primary)" /></BarChart>
            </Chart>
          </>
        ) : <Card className="p-4 text-sm lg:col-span-2 text-muted-foreground">Trend charts need at least two completed scans.</Card>}
      </div>
    </>
  );
}
