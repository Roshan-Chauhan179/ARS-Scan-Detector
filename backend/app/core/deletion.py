"""Safe deletion: scope check, keep-copy protection, hash revalidation, Recycle Bin only."""
import os
from dataclasses import dataclass
from .scanner import hash_file

class DeletionError(Exception):
    pass

def _inside(path: str, root: str) -> bool:
    p, r = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(root))
    try:
        return os.path.commonpath([p, r]) == r
    except ValueError:  # different drives
        return False

@dataclass
class Outcome:
    path: str
    ok: bool
    message: str = ""

class DeletionService:
    def __init__(self, authorized_roots, groups, trash=None):
        """groups: scan result DuplicateGroups. Server-side truth; client paths are never trusted."""
        if trash is None:
            from send2trash import send2trash as trash
        self.roots, self.trash = list(authorized_roots), trash
        self.by_path = {f.path: g for g in groups for f in g.files}
        self.groups = groups

    def _validate(self, selected):
        selected = [os.path.abspath(p) for p in selected]
        for p in selected:
            if p not in self.by_path:
                raise DeletionError(f"Not part of a scanned duplicate group: {p}")
            if not any(_inside(p, r) for r in self.roots):
                raise DeletionError(f"Outside authorized scope: {p}")
            if self.by_path[p].suggested_keep == p:
                raise DeletionError(f"Refusing to delete suggested keep copy: {p}")
        for g in self.groups:
            members = {f.path for f in g.files}
            if members and members <= set(selected):
                raise DeletionError("Selection would remove every copy in a group")
        return selected

    @staticmethod
    def _has_verified_survivor(group, selected_set) -> bool:
        """Re-checks on disk (size + full SHA-256) that at least one copy NOT selected for removal still exists and
        still has the original content. The scan may be old: other copies may have been moved or edited since."""
        for f in group.files:
            if f.path in selected_set:
                continue
            try:
                if os.path.islink(f.path) or not os.path.isfile(f.path) or os.path.getsize(f.path) != group.size:
                    continue
                if hash_file(f.path) == group.sha256:
                    return True
            except OSError:
                continue
        return False

    def preview(self, selected):
        sel = self._validate(selected)
        return {"files": sel, "count": len(sel),
                "total_bytes": sum(self.by_path[p].size for p in sel)}

    def confirm(self, selected, confirmed: bool):
        if confirmed is not True:
            raise DeletionError("Explicit confirmation required")
        out = []
        sel = self._validate(selected)
        selected_set = set(sel)
        survivor_ok: dict = {}  # id(group) -> True when a verified identical copy outside the selection remains
        for p in sel:
            g = self.by_path[p]
            try:
                if id(g) not in survivor_ok:
                    survivor_ok[id(g)] = self._has_verified_survivor(g, selected_set)
                if not survivor_ok[id(g)]:
                    out.append(Outcome(p, False, "refused: no other identical copy is verified to still exist")); continue
                if os.path.islink(p) or not os.path.isfile(p):
                    out.append(Outcome(p, False, "missing or not a regular file")); continue
                if hash_file(p) != g.sha256:
                    out.append(Outcome(p, False, "content changed since scan")); continue
                self.trash(p)
                out.append(Outcome(p, True, "moved to Recycle Bin"))
            except OSError as e:
                out.append(Outcome(p, False, f"locked or inaccessible: {e.strerror or e}"))
        return out
