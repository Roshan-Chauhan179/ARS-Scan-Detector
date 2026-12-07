"""Local document similarity: text extraction, TF-IDF vectors, cosine similarity, grouping.

Similarity is NOT duplication. Files with byte-identical content are excluded here (they belong to the exact
duplicate engine in scanner.py) and only counted. Nothing leaves the machine; no network access is used.

Limitations (also documented for users):
- Lexical, not semantic: TF-IDF compares shared words and word pairs, not meaning or paraphrase.
- Scanned/image-only PDFs have no extractable text and are skipped (no OCR).
- Legacy .doc, .rtf, .odt, spreadsheets and presentations are unsupported.
- Groups are connected components of pairs above the threshold, so a group can chain A~B and B~C while A and C
  are less alike. Each group therefore reports its minimum and average pairwise score.
"""
import os
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

from .scanner import hash_file

SUPPORTED = {".txt", ".md", ".csv", ".log", ".pdf", ".docx"}
MAX_FILE_BYTES = 25 * 1024 * 1024   # larger files are skipped rather than loaded into memory
MAX_TEXT_CHARS = 2_000_000          # text kept per document
MAX_PDF_PAGES = 200
# DOCX is a ZIP. A small file can declare gigabytes of content (a "zip bomb"), and python-docx loads every part into memory,
# so the archive's DECLARED sizes are checked before it is opened. zipfile never yields more bytes than a member declares
# (a lying header ends in a CRC error), so the declared size is a real upper bound on what python-docx can be made to read.
MAX_DOCX_ENTRIES = 2_000
MAX_DOCX_MEMBER_BYTES = 50 * 1024 * 1024
MAX_DOCX_TOTAL_BYTES = 150 * 1024 * 1024
MAX_DOCX_RATIO = 200                # uncompressed:compressed, applied to members above 1 MB (tiny parts compress oddly)
MIN_TOKENS = 20                     # shorter documents give meaningless similarity scores
_WORD = re.compile(r"\w+", re.UNICODE)


class ExtractionError(Exception):
    """Raised with a short, user-safe reason when a document cannot be read."""


class SimilarityUnavailable(RuntimeError):
    """numpy or scikit-learn could not be loaded (for example a compiled .pyd blocked by Windows Application Control).

    Only similarity analysis needs them. Importing them lazily keeps the API, duplicate scanning and migrations
    working when they are unavailable. The message is user-safe (no file paths).
    """


def _import_error_summary(e: BaseException) -> str:
    lines = str(e).splitlines()
    return (lines[0] if lines else type(e).__name__)[:200]


def _load_numpy():
    try:
        import numpy as np
    except ImportError as e:  # includes "DLL load failed ... blocked by an Application Control policy"
        raise SimilarityUnavailable(f"Similarity analysis is unavailable: numpy could not be loaded ({_import_error_summary(e)}). "
                                    "Duplicate scanning is not affected.") from e
    return np


def _load_tfidf():
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
    except ImportError as e:
        raise SimilarityUnavailable(f"Similarity analysis is unavailable: scikit-learn could not be loaded ({_import_error_summary(e)}). "
                                    "Duplicate scanning is not affected.") from e
    return TfidfVectorizer


def warm_libraries():
    """Import numpy and scikit-learn now (they are loaded lazily); raises SimilarityUnavailable if they cannot be loaded."""
    _load_numpy(); _load_tfidf()


@dataclass
class Document:
    path: str
    text: str
    size: int


@dataclass
class SimilarPair:
    a: str
    b: str
    score: float  # 0..1 cosine similarity


@dataclass
class SimilarGroup:
    files: list
    min_score: float
    avg_score: float
    pairs: list = field(default_factory=list)


@dataclass
class SimilarityResult:
    groups: list = field(default_factory=list)
    compared: int = 0
    skipped: list = field(default_factory=list)  # (path, reason)
    exact_duplicate_pairs_excluded: int = 0
    cancelled: bool = False


def normalize(text: str) -> str:
    """Unicode-normalize, lowercase, drop punctuation, collapse whitespace."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(_WORD.findall(text))


def _read_text_file(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read(MAX_TEXT_CHARS * 4)  # bounded read
    for enc in ("utf-8-sig", "utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("cp1252", errors="replace")


def _library_problem(what: str, e: ImportError) -> ExtractionError:
    """A missing package and a package whose compiled files were blocked (Windows Application Control) need different advice."""
    if isinstance(e, ModuleNotFoundError) and "dll" not in str(e).lower():
        return ExtractionError(f"{what} support library not installed")
    return ExtractionError(f"{what} support is unavailable: a required library could not be loaded (it may be blocked by Windows Application Control)")


def check_zip_limits(infos) -> None:
    """Raise ExtractionError if an archive's declared contents are too large to read safely. `infos` = ZipFile.infolist()."""
    if len(infos) > MAX_DOCX_ENTRIES:
        raise ExtractionError("DOCX file has too many parts to read safely")
    total = 0
    for i in infos:
        total += i.file_size
        if i.file_size > MAX_DOCX_MEMBER_BYTES or total > MAX_DOCX_TOTAL_BYTES:
            raise ExtractionError("DOCX file expands to too much data to read safely")
        if i.file_size > 1024 * 1024 and i.file_size > MAX_DOCX_RATIO * max(i.compress_size, 1):
            raise ExtractionError("DOCX file has an abnormal compression ratio and was not opened")


def _read_docx(path: str) -> str:
    import zipfile
    # Standard-library structure check first: a corrupt file is reported as corrupt even when lxml cannot be loaded.
    try:
        with zipfile.ZipFile(path) as z:
            if "word/document.xml" not in z.namelist():
                raise ExtractionError("unreadable or corrupt DOCX file")
            check_zip_limits(z.infolist())  # BEFORE python-docx loads anything
    except zipfile.BadZipFile as e:
        raise ExtractionError("unreadable or corrupt DOCX file") from e
    try:
        import docx  # python-docx (needs lxml, a compiled package)
    except ImportError as e:
        raise _library_problem("DOCX", e) from e
    d = docx.Document(path)
    parts = [p.text for p in d.paragraphs]
    for table in d.tables:
        for row in table.rows:
            parts.extend(c.text for c in row.cells)
    return "\n".join(parts)


def _read_pdf(path: str) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise _library_problem("PDF", e) from e
    reader = PdfReader(path)
    if reader.is_encrypted:
        raise ExtractionError("encrypted PDF")
    out, total = [], 0
    for page in reader.pages[:MAX_PDF_PAGES]:
        t = page.extract_text() or ""
        out.append(t)
        total += len(t)
        if total >= MAX_TEXT_CHARS:
            break
    return "\n".join(out)


def extract_text(path: str) -> Document:
    """Return the document's text or raise ExtractionError with a reason safe to show in the UI."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED:
        raise ExtractionError("unsupported file type")
    try:
        size = os.path.getsize(path)
    except OSError as e:
        raise ExtractionError(f"inaccessible: {e.strerror or 'cannot read file'}") from e
    if size == 0:
        raise ExtractionError("empty file")
    if size > MAX_FILE_BYTES:
        raise ExtractionError("file too large for similarity analysis")
    try:
        if ext == ".pdf":
            text = _read_pdf(path)
        elif ext == ".docx":
            text = _read_docx(path)
        else:
            text = _read_text_file(path)
    except ExtractionError:
        raise
    except OSError as e:
        raise ExtractionError(f"inaccessible: {e.strerror or 'cannot read file'}") from e
    except Exception as e:  # corrupt PDFs/DOCX raise many library-specific errors
        raise ExtractionError(f"unreadable or corrupt {ext[1:].upper()} file") from e
    text = normalize(text[:MAX_TEXT_CHARS])
    if len(text.split()) < MIN_TOKENS:
        raise ExtractionError("too little text to compare" if text else "no extractable text (scanned image?)")
    return Document(path=path, text=text, size=size)


class _DSU:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def find_similar(paths: Iterable[str], threshold: float = 0.8,
                 cancel=None, on_progress: Optional[Callable[[dict], None]] = None,
                 block: int = 512) -> SimilarityResult:
    """Group documents whose TF-IDF cosine similarity is >= threshold (0..1).

    Identical-content files are never reported as similar; they are counted in
    `exact_duplicate_pairs_excluded` and belong to the exact duplicate engine.
    """
    if not 0.0 < threshold <= 1.0:
        raise ValueError("threshold must be in (0, 1]")
    np, TfidfVectorizer = _load_numpy(), _load_tfidf()

    res = SimilarityResult()
    docs: list[Document] = []
    paths = list(paths)
    for i, p in enumerate(paths):
        if cancel is not None and cancel.is_set():
            res.cancelled = True
            return res
        try:
            docs.append(extract_text(p))
        except ExtractionError as e:
            res.skipped.append((p, str(e)))
        if on_progress:
            on_progress({"phase": "extracting", "processed": i + 1, "total": len(paths), "current": p})
    res.compared = len(docs)
    if len(docs) < 2:
        return res

    vec = TfidfVectorizer(sublinear_tf=True, ngram_range=(1, 2), max_features=100_000, min_df=1,
                          dtype=np.float32)  # rows are L2-normalized, so a dot product is the cosine
    X = vec.fit_transform([d.text for d in docs]).tocsr()

    # content hashes, computed lazily and only for candidate pairs
    hashes: dict[int, Optional[str]] = {}

    def digest(i):
        if i not in hashes:
            try:
                hashes[i] = hash_file(docs[i].path)
            except OSError:
                hashes[i] = None
        return hashes[i]

    n = len(docs)
    dsu, pairs = _DSU(n), []
    for start in range(0, n, block):
        if cancel is not None and cancel.is_set():
            res.cancelled = True
            return res
        sims = (X[start:start + block] @ X.T).toarray()
        for r in range(sims.shape[0]):
            i = start + r
            row = sims[r]
            for j in np.nonzero(row[i + 1:] >= threshold)[0] + i + 1:
                if docs[i].size == docs[j].size and digest(i) is not None and digest(i) == digest(int(j)):
                    res.exact_duplicate_pairs_excluded += 1
                    continue
                pairs.append((i, int(j), float(min(row[j], 1.0))))
                dsu.union(i, int(j))
        if on_progress:
            on_progress({"phase": "comparing", "processed": min(start + block, n), "total": n, "current": None})

    comps: dict[int, list] = {}
    for i, j, s in pairs:
        comps.setdefault(dsu.find(i), []).append((i, j, s))
    for plist in comps.values():
        members = sorted({k for i, j, _ in plist for k in (i, j)})
        scores = [s for _, _, s in plist]
        res.groups.append(SimilarGroup(
            files=[docs[k].path for k in members], min_score=min(scores),
            avg_score=sum(scores) / len(scores),
            pairs=[SimilarPair(docs[i].path, docs[j].path, s) for i, j, s in sorted(plist, key=lambda t: -t[2])]))
    res.groups.sort(key=lambda g: (-g.avg_score, g.files[0]))
    return res


@dataclass
class Comparison:
    score: float
    shared_terms: list      # terms present in both documents, strongest first
    only_in_a: list
    only_in_b: list
    excerpt_a: str
    excerpt_b: str


def compare_documents(path_a: str, path_b: str, top_terms: int = 15, excerpt_chars: int = 1200) -> Comparison:
    """Explain why two documents scored as similar. Local only; raises ExtractionError if either is unreadable."""
    np, TfidfVectorizer = _load_numpy(), _load_tfidf()
    a, b = extract_text(path_a), extract_text(path_b)
    vec = TfidfVectorizer(sublinear_tf=True, ngram_range=(1, 2), dtype=np.float32)
    X = vec.fit_transform([a.text, b.text]).toarray()
    terms = np.array(vec.get_feature_names_out())
    score = float(min(X[0] @ X[1], 1.0))
    shared = (X[0] > 0) & (X[1] > 0)
    order = lambda mask, w: [str(t) for t in terms[np.argsort(-(w * mask))][: int(min(top_terms, mask.sum()))]]
    return Comparison(score=score, shared_terms=order(shared, X[0] * X[1]),
                      only_in_a=order(X[0] > 0, X[0] * (X[1] == 0)), only_in_b=order(X[1] > 0, X[1] * (X[0] == 0)),
                      excerpt_a=a.text[:excerpt_chars], excerpt_b=b.text[:excerpt_chars])
