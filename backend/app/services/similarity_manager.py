"""Runs local similarity analysis in the background and stores the results in the database."""
import logging, os, threading, time
from concurrent.futures import ThreadPoolExecutor
from app.core import similarity
from app.core.scanner import iter_files
from app.models import (SimilarityGroup, SimilarityGroupFile, SimilarityPair, SimilarityRun, SimilaritySkipped, utcnow)

log = logging.getLogger("smartscan.similarity")
MAX_DOCUMENTS = 5000   # bounds memory and time; larger sets must be narrowed to fewer folders
MAX_SKIPPED_ROWS = 2000


class SimRuntime:
    def __init__(self):
        self.cancel, self.done = threading.Event(), threading.Event()
        self.started = time.monotonic()
        self.progress = {"phase": "discovering", "processed": 0, "total": 0, "current_file": None}


class SimilarityManager:
    def __init__(self, session_factory):
        self.sf, self.runtimes = session_factory, {}
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="similarity")

    def get(self, run_id): return self.runtimes.get(run_id)

    def running_count(self): return sum(1 for r in self.runtimes.values() if not r.done.is_set())

    def start(self, run_id, roots, recursive, excluded, threshold):
        rt = SimRuntime(); self.runtimes[run_id] = rt
        self.pool.submit(self._run, run_id, rt, list(roots), recursive, list(excluded), threshold)

    def cancel(self, run_id) -> bool:
        rt = self.runtimes.get(run_id)
        if not rt or rt.done.is_set():
            return False
        rt.cancel.set(); return True

    def _run(self, run_id, rt, roots, recursive, excluded, threshold):
        def cb(p):
            rt.progress = {"phase": p["phase"], "processed": p["processed"], "total": p["total"], "current_file": p.get("current")}
        try:
            errors = []
            paths = list(iter_files(roots, recursive, similarity.SUPPORTED, excluded, errors))
            if len(paths) > MAX_DOCUMENTS:
                self._finish(run_id, "failed", found=len(paths),
                             error=f"{len(paths)} documents found; the limit is {MAX_DOCUMENTS}. Choose fewer folders.")
                return
            rt.progress = dict(rt.progress, phase="loading analysis libraries")
            t0 = time.monotonic()
            similarity.warm_libraries()  # first use imports numpy/scikit-learn; log how long it took
            log.info("similarity run %s: analysis libraries ready in %.1fs", run_id, time.monotonic() - t0)
            result = similarity.find_similar(paths, threshold=threshold, cancel=rt.cancel, on_progress=cb)
            self._persist(run_id, len(paths), result)
        except similarity.SimilarityUnavailable as e:
            log.warning("similarity run %s cannot start: %s", run_id, e)
            self._finish(run_id, "failed", error=str(e))
        except Exception:
            log.exception("similarity run %s failed", run_id)
            self._finish(run_id, "failed", error="Unexpected error; see the application log.")
        finally:
            self._ensure_terminal(run_id)
            rt.done.set(); self.runtimes.pop(run_id, None)

    def _ensure_terminal(self, run_id):
        """Whatever happened in the worker, a run must not stay 'running' forever (the UI would wait without end)."""
        try:
            with self.sf() as db:
                run = db.get(SimilarityRun, run_id)
                if run and run.status == "running":
                    run.status, run.completed_at = "failed", utcnow()
                    run.error_message = run.error_message or "The analysis ended unexpectedly; see the application log."
                    db.commit()
        except Exception:
            log.exception("could not finalize similarity run %s", run_id)

    def _finish(self, run_id, status, found=0, error=None):
        with self.sf() as db:
            run = db.get(SimilarityRun, run_id)
            if run:
                run.status, run.documents_found, run.error_message, run.completed_at = status, found, error, utcnow()
                db.commit()

    def _persist(self, run_id, found, result):
        with self.sf() as db:  # single transaction: a run is stored completely or not at all
            run = db.get(SimilarityRun, run_id)
            run.documents_found, run.documents_compared = found, result.compared
            run.documents_skipped = len(result.skipped)
            run.exact_duplicates_excluded = result.exact_duplicate_pairs_excluded
            run.completed_at = utcnow()
            if result.cancelled:
                run.status = "cancelled"; db.commit(); return
            for path, reason in result.skipped[:MAX_SKIPPED_ROWS]:
                db.add(SimilaritySkipped(run_id=run_id, file_path=path, reason=reason[:255]))
            for g in result.groups:
                grp = SimilarityGroup(run_id=run_id, file_count=len(g.files), min_score=g.min_score, avg_score=g.avg_score)
                db.add(grp); db.flush()
                rows = {}
                for path in g.files:
                    try:
                        size = os.path.getsize(path)
                    except OSError:
                        size = 0
                    rows[path] = SimilarityGroupFile(group_id=grp.id, file_path=path, filename=os.path.basename(path), file_size=size)
                    db.add(rows[path])
                db.flush()
                for p in g.pairs:
                    db.add(SimilarityPair(group_id=grp.id, file_a_id=rows[p.a].id, file_b_id=rows[p.b].id, score=p.score))
            run.group_count = len(result.groups)
            run.status = "completed"
            db.commit()
        log.info("similarity run %s finished: compared=%s groups=%s skipped=%s", run_id, result.compared,
                 len(result.groups), len(result.skipped))

    def recover_interrupted(self):
        with self.sf() as db:
            for r in db.query(SimilarityRun).filter(SimilarityRun.status == "running"):
                r.status, r.error_message, r.completed_at = "failed", "Interrupted by application restart.", utcnow()
            db.commit()

    def shutdown(self):
        for rt in list(self.runtimes.values()):
            rt.cancel.set()
        self.pool.shutdown(wait=False, cancel_futures=True)
