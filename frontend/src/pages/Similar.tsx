import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../services/api";
import type { SimilarityGroup, SimilarityRun } from "../types/api";
import { Badge, Button, Card, EmptyState, ErrorState, Loading, Modal, PageHeader, StatusBadge } from "../components/common";
import { Progress } from "../components/ui/progress";
import { Slider } from "../components/ui/slider";
import { formatBytes, formatDate } from "../utils/format";

const PAGE = 10;
const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

function Terms({ label, terms }: { label: string; terms: string[] }) {
  return (
    <div>
      <h4 className="mb-1 text-sm font-medium">{label}</h4>
      {terms.length === 0 ? <p className="text-sm text-muted-foreground">None</p> : <p className="flex flex-wrap gap-1">{terms.map((t) => <Badge key={t}>{t}</Badge>)}</p>}
    </div>
  );
}

function CompareModal({ group, onClose }: { group: SimilarityGroup | null; onClose: () => void }) {
  const [a, setA] = useState<number | null>(null), [b, setB] = useState<number | null>(null);
  useEffect(() => { if (group) { setA(group.pairs[0]?.file_a_id ?? group.files[0]?.id ?? null); setB(group.pairs[0]?.file_b_id ?? group.files[1]?.id ?? null); } }, [group]);
  const q = useQuery({
    queryKey: ["compare", group?.id, a, b], queryFn: () => api.compareDocs(group!.id, a!, b!),
    enabled: group != null && a != null && b != null && a !== b, retry: false,
  });
  const sel = "w-full rounded-md border border-input bg-card px-2 py-1 text-sm";
  return (
    <Modal open={group != null} onClose={onClose} title="Compare documents"
      description="Similarity means the documents share much of their wording. It does not mean they are identical, and nothing here is deleted.">
      {group && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            {([["Document A", a, setA], ["Document B", b, setB]] as const).map(([label, val, set]) => (
              <label key={label} className="text-sm">{label}
                <select className={sel} value={val ?? ""} onChange={(e) => set(Number(e.target.value))}>
                  {group.files.map((f) => <option key={f.id} value={f.id}>{f.filename}</option>)}
                </select>
              </label>
            ))}
          </div>
          {a === b && <p role="alert" className="text-sm text-destructive">Choose two different documents.</p>}
          {q.isPending && a !== b && <Loading label="Reading both documents locally" />}
          {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
          {q.data && (
            <>
              <p className="text-lg font-semibold">Similarity: {pct(q.data.score)}</p>
              <dl className="grid gap-2 text-sm sm:grid-cols-2">
                {[q.data.file_a, q.data.file_b].map((f, i) => (
                  <div key={f.id}><dt className="text-muted-foreground">{i === 0 ? "A" : "B"}: location</dt><dd className="break-all">{f.file_path}</dd><dd className="text-muted-foreground">{formatBytes(f.file_size)}</dd></div>
                ))}
              </dl>
              <Terms label="Strongest shared terms" terms={q.data.shared_terms} />
              <div className="grid gap-3 sm:grid-cols-2"><Terms label="Mostly only in A" terms={q.data.only_in_a} /><Terms label="Mostly only in B" terms={q.data.only_in_b} /></div>
              <div className="grid gap-3 sm:grid-cols-2">
                {[q.data.excerpt_a, q.data.excerpt_b].map((t, i) => (
                  <div key={i}><h4 className="mb-1 text-sm font-medium">Start of {i === 0 ? "A" : "B"} (normalized text)</h4><p className="max-h-48 overflow-auto rounded-md border border-border p-2 text-xs break-words">{t}</p></div>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </Modal>
  );
}

function RunProgress({ run }: { run: SimilarityRun }) {
  const qc = useQueryClient();
  const cancel = useMutation({ mutationFn: () => api.cancelSimilarity(run.id), onError: (e) => toast.error((e as Error).message) });
  const p = run.progress;
  const percent = p && p.total ? Math.min(100, Math.round((p.processed * 100) / p.total)) : null;
  return (
    <Card className="space-y-2 p-4" >
      <div className="flex items-center justify-between"><h3 className="font-medium">Run #{run.id} in progress</h3><StatusBadge status={run.status} /></div>
      <div aria-live="polite" className="space-y-2 text-sm">
        {percent != null ? <><Progress value={percent} aria-label="Similarity progress" /><p>{p!.phase === "extracting" ? "Reading documents" : "Comparing documents"}: {p!.processed} of {p!.total}</p></> : <p>Finding documents under the scanned folders.</p>}
        {p?.current_file && <p className="break-all text-muted-foreground">{p.current_file}</p>}
      </div>
      <Button variant="secondary" disabled={cancel.isPending} onClick={() => cancel.mutate(undefined, { onSuccess: () => qc.invalidateQueries({ queryKey: ["similarity-run", run.id] }) })}>Cancel</Button>
    </Card>
  );
}

export default function Similar() {
  const qc = useQueryClient();
  const scans = useQuery({ queryKey: ["scans", "completed-for-similarity"], queryFn: () => api.scans(50, 0, "completed") });
  const [scanId, setScanId] = useState<number | null>(null), [threshold, setThreshold] = useState(80);
  const [runId, setRunId] = useState<number | null>(null), [page, setPage] = useState(0);
  const [search, setSearch] = useState(""), [minScore, setMinScore] = useState(0), [compare, setCompare] = useState<SimilarityGroup | null>(null);
  const [showSkipped, setShowSkipped] = useState(false);

  const runs = useQuery({ queryKey: ["similarity-runs"], queryFn: () => api.similarityRuns(undefined, 15) });
  useEffect(() => { if (scanId == null && scans.data?.items[0]) setScanId(scans.data.items[0].id); }, [scans.data, scanId]);
  useEffect(() => { if (runId == null && runs.data?.items[0]) setRunId(runs.data.items[0].id); }, [runs.data, runId]);

  const run = useQuery({
    queryKey: ["similarity-run", runId], queryFn: () => api.similarityRun(runId!), enabled: runId != null,
    refetchInterval: (q) => (q.state.data?.status === "running" ? 1000 : false),
  });
  const finished = run.data && run.data.status !== "running";
  useEffect(() => {
    if (!run.data) return;
    if (run.data.status === "completed") toast.success(`Similarity run #${run.data.id} finished`, { description: `${run.data.group_count} groups found` });
    if (run.data.status === "failed") toast.error(`Similarity run #${run.data.id} failed`, { description: run.data.error_message ?? undefined });
    if (run.data.status !== "running") qc.invalidateQueries({ queryKey: ["similarity-runs"] });
  }, [run.data?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  const groups = useQuery({
    queryKey: ["similarity-groups", runId, page, search, minScore], enabled: runId != null && run.data?.status === "completed",
    queryFn: () => api.similarityGroups(runId!, PAGE, page * PAGE, search.trim() || undefined, minScore),
  });
  const skipped = useQuery({ queryKey: ["similarity-skipped", runId], queryFn: () => api.similaritySkipped(runId!), enabled: showSkipped && runId != null && !!finished });

  const start = useMutation({
    mutationFn: () => api.startSimilarity(scanId!, threshold / 100),
    onSuccess: (r) => { setRunId(r.id); setPage(0); qc.invalidateQueries({ queryKey: ["similarity-runs"] }); toast.info(`Similarity run #${r.id} started`); },
    onError: (e) => toast.error((e as Error).message),
  });

  if (scans.isPending || runs.isPending) return <Loading />;
  if (scans.isError) return <ErrorState error={scans.error} onRetry={() => scans.refetch()} />;
  if (runs.isError) return <ErrorState error={runs.error} onRetry={() => runs.refetch()} />;
  const noScans = scans.data.items.length === 0;
  const pages = groups.data ? Math.max(1, Math.ceil(groups.data.total / PAGE)) : 1;

  return (
    <>
      <PageHeader title="Similar Documents" />
      <p className="mb-4 text-sm text-muted-foreground">Finds documents with similar wording using TF-IDF and cosine similarity. Everything runs on this computer; no document is uploaded. This is separate from exact duplicates: similar documents are never treated as duplicates and cannot be deleted from this page. Supported: TXT, MD, CSV, LOG, PDF (with text) and DOCX.</p>
      {noScans ? (
        <EmptyState title="Run a scan first" action={<Link to="/scan" className="text-primary underline">Go to Scan Files</Link>}>Similarity analysis uses the folders of a completed scan.</EmptyState>
      ) : (
        <div className="space-y-4">
          <Card className="p-4">
            <form className="grid items-end gap-4 lg:grid-cols-[1fr_1fr_auto]" onSubmit={(e) => { e.preventDefault(); start.mutate(); }}>
              <label className="text-sm">Scan (folders to analyze)
                <select className="mt-1 w-full min-w-0 rounded-md border border-input bg-card px-2 py-2 text-sm" value={scanId ?? ""} onChange={(e) => setScanId(Number(e.target.value))}>
                  {scans.data.items.map((s) => <option key={s.id} value={s.id}>#{s.id} {s.scan_name} ({formatDate(s.completed_at)})</option>)}
                </select>
              </label>
              <div className="text-sm"><span id="thr">Minimum similarity: <strong>{threshold}%</strong></span>
                <Slider className="my-4 lg:mt-3" aria-labelledby="thr" min={50} max={100} step={1} value={[threshold]} onValueChange={(v) => setThreshold(v[0])} />
              </div>
              <Button type="submit" className="w-full lg:w-auto" disabled={start.isPending || scanId == null || run.data?.status === "running"}>{start.isPending ? "Starting" : "Analyze documents"}</Button>
            </form>
          </Card>

          {run.data?.status === "running" && <RunProgress run={run.data} />}
          {run.isError && <ErrorState error={run.error} onRetry={() => run.refetch()} />}

          {run.data && finished && (
            <>
              <Card className="p-4 text-sm">
                <div className="mb-2 flex flex-wrap items-center gap-2"><h3 className="font-medium">Run #{run.data.id}</h3><StatusBadge status={run.data.status} /><span className="text-muted-foreground">threshold {pct(run.data.threshold)}</span></div>
                {run.data.error_message && <p role="alert" className="text-destructive">{run.data.error_message}</p>}
                <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                  <div><dt className="text-muted-foreground">Documents found</dt><dd className="text-lg font-semibold">{run.data.documents_found}</dd></div>
                  <div><dt className="text-muted-foreground">Compared</dt><dd className="text-lg font-semibold">{run.data.documents_compared}</dd></div>
                  <div><dt className="text-muted-foreground">Similar groups</dt><dd className="text-lg font-semibold">{run.data.group_count}</dd></div>
                  <div><dt className="text-muted-foreground">Skipped</dt><dd className="text-lg font-semibold">{run.data.documents_skipped}{run.data.documents_skipped > 0 && <Button variant="ghost" size="sm" className="ml-1" onClick={() => setShowSkipped(true)}>Why?</Button>}</dd></div>
                </dl>
                {run.data.exact_duplicates_excluded > 0 && <p className="mt-2 text-muted-foreground">{run.data.exact_duplicates_excluded} pair(s) of byte-identical files were left out: those are exact duplicates and appear on the <Link className="text-primary underline" to="/duplicates">Duplicates</Link> page.</p>}
              </Card>

              {run.data.status === "completed" && (
                <>
                  <div className="grid gap-3 text-sm sm:flex sm:flex-wrap sm:items-end">
                    <label className="block">Search file name or folder<input className="mt-1 block w-full rounded-md border border-input bg-card px-3 py-2 text-sm" value={search} maxLength={200} onChange={(e) => { setSearch(e.target.value); setPage(0); }} placeholder="e.g. budget" /></label>
                    <label className="block">Minimum group similarity
                      <select className="mt-1 block w-full rounded-md border border-input bg-card px-3 py-2 text-sm" value={minScore} onChange={(e) => { setMinScore(Number(e.target.value)); setPage(0); }}>
                        {[0, 0.6, 0.7, 0.8, 0.9, 0.95].map((v) => <option key={v} value={v}>{v === 0 ? "Any" : `${v * 100}%+`}</option>)}
                      </select>
                    </label>
                  </div>
                  {groups.isPending ? <Loading label="Loading groups" /> : groups.isError ? <ErrorState error={groups.error} onRetry={() => groups.refetch()} /> :
                    groups.data.total === 0 ? <EmptyState title="No similar documents">{search || minScore ? "No group matches these filters." : "No documents reached the similarity threshold in this run."}</EmptyState> : (
                      <div className="space-y-3">
                        {groups.data.items.map((g) => (
                          <Card key={g.id} className="p-3 sm:p-4">
                            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                              <div className="flex flex-wrap items-center gap-2"><Badge tone="success">{pct(g.avg_score)} average</Badge><span className="text-sm text-muted-foreground">lowest pair {pct(g.min_score)} · {g.file_count} documents</span></div>
                              <Button variant="secondary" onClick={() => setCompare(g)}>Compare</Button>
                            </div>
                            <ul className="divide-y divide-border text-sm">
                              {g.files.map((f) => <li key={f.id} className="py-2"><p className="font-medium">{f.filename}</p><p className="break-all text-muted-foreground">{f.file_path} · {formatBytes(f.file_size)}</p></li>)}
                            </ul>
                          </Card>
                        ))}
                        <div className="flex flex-wrap items-center justify-between gap-2 text-sm"><span>Page {page + 1} of {pages} ({groups.data.total} groups)</span>
                          <div className="flex gap-2"><Button variant="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button><Button variant="secondary" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</Button></div></div>
                      </div>
                    )}
                </>
              )}
            </>
          )}
          {!run.data && !start.isPending && <EmptyState title="No analysis yet">Choose a scan and a threshold, then analyze its documents.</EmptyState>}

          {runs.data.items.length > 1 && (
            <Card className="p-4 text-sm"><h3 className="mb-2 font-medium">Previous runs</h3>
              <ul className="space-y-1">{runs.data.items.map((r) => (
                <li key={r.id}><button className={`w-full rounded px-2 py-2 text-left hover:bg-muted sm:w-auto ${r.id === runId ? "font-semibold" : ""}`} onClick={() => { setRunId(r.id); setPage(0); }}>
                  Run #{r.id} · scan #{r.scan_id} · {formatDate(r.started_at)} · {r.status} · {r.group_count} groups</button></li>))}</ul></Card>
          )}
        </div>
      )}
      <CompareModal group={compare} onClose={() => setCompare(null)} />
      <Modal open={showSkipped} onClose={() => setShowSkipped(false)} title="Documents that were not compared" description="Unsupported, empty, too short, encrypted, scanned (image-only) or unreadable files are skipped, never guessed.">
        {skipped.isPending ? <Loading /> : skipped.isError ? <ErrorState error={skipped.error} /> :
          <ul className="space-y-1 text-sm">{skipped.data.map((s, i) => <li key={i} className="break-all"><span className="text-muted-foreground">{s.file_path}</span>: {s.reason}</li>)}</ul>}
      </Modal>
    </>
  );
}
