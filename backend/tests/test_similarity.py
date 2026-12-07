import os
import threading

import pytest

from app.core.similarity import ExtractionError, extract_text, find_similar, normalize

BASE = ("The quarterly budget review covers marketing spend, engineering headcount, cloud hosting costs, "
        "office leases and travel. Finance recommends reducing vendor contracts while protecting research funding. "
        "Approval from the board is expected before the end of the fiscal year and all departments must comply. ")
OTHER = ("Preheat the oven and whisk the eggs with sugar until pale. Fold in the flour gently, add vanilla and "
         "a pinch of salt, then bake the sponge until golden. Let it cool before spreading jam and whipped cream "
         "between the layers and dusting the top with powdered sugar for serving to guests. ")


def w(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return str(p)


def make_pdf(path, text):
    """Minimal single-page text PDF built by hand so the test needs no PDF-writing library."""
    stream = f"BT /F1 12 Tf 50 700 Td ({text}) Tj ET".encode("latin-1")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    path.write_bytes(bytes(out))
    return str(path)


def test_normalize_is_case_punctuation_and_unicode_insensitive():
    assert normalize("  Hello,   WORLD!\n\tÉcole ") == "hello world école"
    assert normalize("ＡＢＣ") == "abc"  # full-width letters fold to ASCII


def test_similar_but_not_identical_documents_are_grouped(tmp_path):
    a = w(tmp_path / "a.txt", BASE)
    b = w(tmp_path / "b.txt", BASE + "An addendum about parking permits was added later. ")
    c = w(tmp_path / "c.txt", OTHER)
    r = find_similar([a, b, c], threshold=0.7)
    assert len(r.groups) == 1
    g = r.groups[0]
    assert sorted(g.files) == sorted([a, b]) and c not in g.files
    assert 0.7 <= g.min_score <= g.avg_score <= 1.0
    assert r.compared == 3 and r.skipped == []


def test_unrelated_documents_are_not_grouped(tmp_path):
    r = find_similar([w(tmp_path / "a.txt", BASE), w(tmp_path / "c.txt", OTHER)], threshold=0.5)
    assert r.groups == []


def test_identical_files_are_excluded_and_counted_not_reported_as_similar(tmp_path):
    a = w(tmp_path / "a.txt", BASE)
    b = w(tmp_path / "copy.txt", BASE)  # byte-identical: an exact duplicate, not a "similar" document
    r = find_similar([a, b], threshold=0.5)
    assert r.groups == [] and r.exact_duplicate_pairs_excluded == 1


def test_same_text_different_bytes_is_similar_not_exact(tmp_path):
    a = w(tmp_path / "a.txt", BASE)
    b = w(tmp_path / "b.txt", BASE.upper())  # same words, different bytes
    r = find_similar([a, b], threshold=0.9)
    assert len(r.groups) == 1 and r.exact_duplicate_pairs_excluded == 0


def test_same_name_different_content_is_not_similar(tmp_path):
    a = w(tmp_path / "x" / "report.txt", BASE)
    b = w(tmp_path / "y" / "report.txt", OTHER)
    assert find_similar([a, b], threshold=0.5).groups == []


def test_empty_tiny_unsupported_and_missing_files_are_skipped_with_reasons(tmp_path):
    empty = tmp_path / "empty.txt"; empty.write_bytes(b"")
    tiny = w(tmp_path / "tiny.txt", "just a few words")
    exe = tmp_path / "prog.exe"; exe.write_bytes(b"MZ" + b"\x00" * 100)
    missing = str(tmp_path / "nope.txt")
    good = [w(tmp_path / "a.txt", BASE), w(tmp_path / "b.txt", BASE + "extra words here")]
    r = find_similar([str(empty), tiny, str(exe), missing] + good, threshold=0.7)
    reasons = dict(r.skipped)
    assert reasons[str(empty)] == "empty file"
    assert "too little text" in reasons[tiny]
    assert reasons[str(exe)] == "unsupported file type"
    assert reasons[missing].startswith("inaccessible")
    assert len(r.groups) == 1 and r.compared == 2


def test_permission_error_is_skipped_gracefully(tmp_path):
    if os.name == "nt" or os.geteuid() == 0:
        pytest.skip("cannot simulate an unreadable file as this user/platform")
    p = w(tmp_path / "locked.txt", BASE); os.chmod(p, 0)
    try:
        with pytest.raises(ExtractionError, match="inaccessible"):
            extract_text(p)
    finally:
        os.chmod(p, 0o644)


def test_permission_error_via_open_failure(tmp_path, monkeypatch):
    p = w(tmp_path / "locked.txt", BASE)
    import builtins
    real = builtins.open
    def deny(path, *a, **k):
        if str(path) == p:
            raise PermissionError(13, "Permission denied")
        return real(path, *a, **k)
    monkeypatch.setattr(builtins, "open", deny)
    with pytest.raises(ExtractionError, match="inaccessible: Permission denied"):
        extract_text(p)


def test_corrupt_pdf_and_docx_are_skipped_not_fatal(tmp_path):
    bad_pdf = tmp_path / "bad.pdf"; bad_pdf.write_bytes(b"%PDF-1.4 this is not really a pdf " * 5)
    bad_docx = tmp_path / "bad.docx"; bad_docx.write_bytes(b"not a zip file at all " * 10)
    r = find_similar([str(bad_pdf), str(bad_docx)])
    msgs = dict(r.skipped)
    assert "corrupt" in msgs[str(bad_pdf)] and "corrupt" in msgs[str(bad_docx)]


def test_docx_extraction_and_similarity(tmp_path):
    docx = pytest.importorskip("docx", exc_type=ImportError)  # a blocked (not just missing) lxml is an environment limit, tested separately below
    def mk(name, text):
        d = docx.Document(); d.add_paragraph(text); p = tmp_path / name; d.save(str(p)); return str(p)
    a, b = mk("a.docx", BASE), mk("b.docx", BASE + "Extra closing remarks for the record.")
    assert "quarterly budget review" in extract_text(a).text
    r = find_similar([a, b], threshold=0.7)
    assert len(r.groups) == 1


def test_pdf_extraction_and_cross_format_similarity(tmp_path):
    pytest.importorskip("pypdf")
    pdf = make_pdf(tmp_path / "a.pdf", BASE.replace("(", "").replace(")", ""))
    assert "quarterly budget review" in extract_text(pdf).text
    txt = w(tmp_path / "a.txt", BASE + "Plus one short appended sentence about holidays.")
    r = find_similar([pdf, txt], threshold=0.7)
    assert len(r.groups) == 1 and sorted(r.groups[0].files) == sorted([pdf, txt])


def test_cp1252_and_utf8_bom_text_files_decode(tmp_path):
    p1 = tmp_path / "bom.txt"; p1.write_bytes(b"\xef\xbb\xbf" + BASE.encode())
    p2 = tmp_path / "legacy.txt"; p2.write_bytes((BASE + " caf\xe9 na\xefve").encode("latin-1"))
    assert extract_text(str(p1)).text.startswith("the quarterly")
    assert "café" in extract_text(str(p2)).text


def test_unicode_filenames_work(tmp_path):
    a = w(tmp_path / "résumé_日本.txt", BASE)
    b = w(tmp_path / "ドキュメント.txt", BASE + " tail words appended here")
    assert len(find_similar([a, b], threshold=0.7).groups) == 1


def test_threshold_validation_and_single_document(tmp_path):
    a = w(tmp_path / "a.txt", BASE)
    for bad in (0, -0.1, 1.5):
        with pytest.raises(ValueError):
            find_similar([a], threshold=bad)
    r = find_similar([a], threshold=0.8)
    assert r.groups == [] and r.compared == 1


def test_cancellation_returns_cancelled_flag(tmp_path):
    ev = threading.Event(); ev.set()
    r = find_similar([w(tmp_path / "a.txt", BASE)], cancel=ev)
    assert r.cancelled is True and r.groups == []


def test_group_reports_chain_honestly(tmp_path):
    """A~B and B~C can group A with C even though A and C are less alike; min_score exposes that."""
    a = w(tmp_path / "a.txt", BASE)
    b = w(tmp_path / "b.txt", BASE + OTHER[:120])
    c = w(tmp_path / "c.txt", BASE + OTHER)
    r = find_similar([a, b, c], threshold=0.6)
    assert len(r.groups) == 1 and len(r.groups[0].files) == 3
    assert r.groups[0].min_score <= r.groups[0].avg_score


def test_progress_callback_and_block_boundaries(tmp_path):
    paths = [w(tmp_path / f"d{i}.txt", BASE + f" unique marker number {i} " * 3) for i in range(5)]
    events = []
    r = find_similar(paths, threshold=0.95, on_progress=events.append, block=2)  # forces multiple blocks
    assert {e["phase"] for e in events} == {"extracting", "comparing"}
    assert r.compared == 5


def test_compare_documents_explains_score(tmp_path):
    from app.core.similarity import compare_documents
    a = w(tmp_path / "a.txt", BASE + "zebra zebra zebra stripes ")
    b = w(tmp_path / "b.txt", BASE + "giraffe giraffe giraffe neck ")
    c = compare_documents(a, b)
    assert 0.5 < c.score < 1.0
    assert "budget" in " ".join(c.shared_terms)
    assert "zebra" in c.only_in_a and "giraffe" in c.only_in_b
    assert "zebra" not in c.only_in_b and c.excerpt_a.startswith("the quarterly")


def test_compare_documents_unreadable_raises(tmp_path):
    from app.core.similarity import compare_documents
    with pytest.raises(ExtractionError):
        compare_documents(str(tmp_path / "missing.txt"), w(tmp_path / "b.txt", BASE))


def test_iter_files_filters_to_supported_types(tmp_path):
    from app.core.scanner import iter_files
    from app.core.similarity import SUPPORTED
    w(tmp_path / "a.txt", BASE); w(tmp_path / "b.exe", "x"); w(tmp_path / "sub" / "c.pdf", "x")
    names = sorted(os.path.basename(p) for p in iter_files([str(tmp_path)], extensions=SUPPORTED))
    assert names == ["a.txt", "c.pdf"]


def test_blocked_docx_library_gives_a_clear_reason_and_corrupt_files_are_still_reported(tmp_path, monkeypatch):
    """lxml/python-docx blocked by Windows Application Control: the file is skipped with an accurate reason, never a crash,
    and a corrupt DOCX is still reported as corrupt (checked with the standard library before any compiled code loads)."""
    import builtins, zipfile
    real_import = builtins.__import__
    def blocked(name, *a, **k):
        if name == "docx" or name.startswith("docx."):
            raise ImportError("DLL load failed while importing etree: An Application Control policy has blocked this file.")
        return real_import(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", blocked)
    good = tmp_path / "ok.docx"
    with zipfile.ZipFile(good, "w") as z: z.writestr("word/document.xml", "<x/>")
    bad = tmp_path / "bad.docx"; bad.write_bytes(b"not a zip " * 20)
    with pytest.raises(ExtractionError, match="blocked by Windows Application Control"):
        extract_text(str(good))
    with pytest.raises(ExtractionError, match="corrupt"):
        extract_text(str(bad))
