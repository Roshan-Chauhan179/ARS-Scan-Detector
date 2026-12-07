import json, logging, os, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from app.core import scanner
from app.core import cleanup
from app.services.stats import prune_superseded
from app.models import CleanupItem, DupGroup, DupGroupFile, File, Scan, ScanError, ScanExtensionStat, utcnow

log = logging.getLogger("smartscan.scans")
MAX_ERRORS = 1000

class Runtime:
    def __init__(self):
        self.cancel, self.done = threading.Event(), threading.Event()
        self.started = time.monotonic()
        self.progress = {"phase": "discovering", "processed": 0, "to_hash": 0, "current_file": None, "files_discovered": 0}

class ScanManager:
    def __init__(self, session_factory, workers=2):
        self.sf, self.runtimes = session_factory, {}
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="scan")

    def get(self, scan_id): return self.runtimes.get(scan_id)

    def running_count(self): return sum(1 for r in self.runtimes.values() if not r.done.is_set())

    def start(self, scan_id, roots, recursive, extensions, excluded, large_threshold=cleanup.DEFAULT_LARGE_BYTES):
        rt = Runtime(); self.runtimes[scan_id] = rt
        self.pool.submit(self._run, scan_id, rt, list(roots), recursive, extensions, excluded, large_threshold)

    def cancel(self, scan_id) -> bool:
        rt = self.runtimes.get(scan_id)
        if not rt or rt.done.is_set():
            return False
        rt.cancel.set(); return True

    def _run(self, scan_id, rt, roots, recursive, extensions, excluded, large_threshold=cleanup.DEFAULT_LARGE_BYTES):
        def cb(p):
            rt.progress = {"phase": "hashing", "processed": p["processed"], "to_hash": p["to_hash"],
                           "current_file": p["current"], "files_discovered": p["discovered"]}
        try:
            result = scanner.scan(roots, recursive=recursive, extensions=extensions or None,
                                  excluded=excluded, cancel=rt.cancel, on_progress=cb, large_threshold=large_threshold)
            self._persist(scan_id, result)
        except Exception:
            log.exception("scan %s failed", scan_id)
            self._set_status(scan_id, "failed")
        finally:
            rt.done.set(); self.runtimes.pop(scan_id, None)

    def _set_status(self, scan_id, status):
        with self.sf() as db:
            s = db.get(Scan, scan_id)
            if s:
                s.scan_status, s.completed_at = status, utcnow(); db.commit()

    def _persist(self, scan_id, result):
        with self.sf() as db:
            scan = db.get(Scan, scan_id)
            scan.total_files = result.total_files
            scan.total_bytes = result.total_bytes
            for ext, (count, size) in ([] if result.cancelled else result.ext_stats.items()):  # partial data is not stored
                db.add(ScanExtensionStat(scan_id=scan_id, extension=ext[:32], file_count=count, total_bytes=size))
            for root, reason in result.roots_dropped:
                db.add(ScanError(scan_id=scan_id, file_path=root, error_message=f"folder not scanned separately: {reason}"))
            for path, msg in result.errors[:MAX_ERRORS]:
                db.add(ScanError(scan_id=scan_id, file_path=path or "", error_message=msg[:2000]))
            if result.cancelled:
                scan.scan_status = "cancelled"
            else:
                self._persist_cleanup(db, scan_id, result)
                for g in result.groups:
                    dg = DupGroup(scan_id=scan_id, sha256_hash=g.sha256, file_size=g.size, duplicate_count=len(g.files))
                    db.add(dg); db.flush()
                    for f in g.files:
                        fr = File(scan_id=scan_id, filename=os.path.basename(f.path), file_path=f.path,
                                  extension=os.path.splitext(f.path)[1].lower(), file_size=f.size, sha256_hash=f.sha256,
                                  modified_at=datetime.fromtimestamp(f.mtime, timezone.utc).replace(tzinfo=None))
                        db.add(fr); db.flush()
                        db.add(DupGroupFile(group_id=dg.id, file_id=fr.id, suggested_keep=(f.path == g.suggested_keep)))
                scan.duplicate_groups = len(result.groups)
                scan.duplicate_files = sum(len(g.files) - 1 for g in result.groups)
                scan.recoverable_bytes = result.recoverable_bytes
                scan.scan_status = "completed"
            scan.completed_at = utcnow()
            db.flush()
            if scan.scan_status == "completed":
                prune_superseded(db, scan)  # repeated scans of the same targets replace, not pile up, detail rows
            db.commit()
        log.info("scan %s finished: files=%s groups=%s errors=%s cancelled=%s", scan_id, result.total_files,
                 len(result.groups), len(result.errors), result.cancelled)

    @staticmethod
    def _persist_cleanup(db, scan_id, result):
        rows = [(cleanup.KIND_LARGE, p, sz, mt, "Larger than the size threshold") for p, sz, mt in result.large_files]
        rows += [(cleanup.KIND_JUNK, p, sz, mt, why) for p, sz, mt, why in result.junk_files]
        rows += [(cleanup.KIND_EMPTY, p, 0, mt, "Contains no files") for p, mt in result.empty_dirs]
        for kind, path, size, mtime, why in rows:
            db.add(CleanupItem(scan_id=scan_id, kind=kind, path=path, filename=os.path.basename(path) or path,
                               size=size, mtime=mtime, reason=why))
        for kind, total, kept in ((cleanup.KIND_LARGE, result.large_total, len(result.large_files)),
                                  (cleanup.KIND_JUNK, result.junk_total, len(result.junk_files)),
                                  (cleanup.KIND_EMPTY, result.empty_total, len(result.empty_dirs))):
            if total > kept:
                db.add(ScanError(scan_id=scan_id, file_path="", error_message=f"{kind}: {total} found, only the first {kept} are listed"))

    def recover_interrupted(self):
        with self.sf() as db:
            for s in db.query(Scan).filter(Scan.scan_status.in_(["pending", "running"])):
                s.scan_status, s.completed_at = "failed", utcnow()
            db.commit()

    def shutdown(self):
        for rt in list(self.runtimes.values()):
            rt.cancel.set()
        self.pool.shutdown(wait=False, cancel_futures=True)
