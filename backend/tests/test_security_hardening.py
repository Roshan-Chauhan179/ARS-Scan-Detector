"""Security regression tests that need only the standard library (unittest, so they also run under pytest).

Covers: temporary-upload cleanup can only ever remove the app's own .part-<hex> file, DOCX decompression-bomb limits,
the batch-id pattern, and static-file path traversal."""
import os, shutil, tempfile, unittest, zipfile
from pathlib import Path
from app.utils import uploads as pol
from app.utils.static import resolve_static
from app.core import similarity as sim

PART = ".part-" + "ab" * 16  # 32 hex chars


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.batch = self.tmp / "batch"; self.batch.mkdir()
        self.original = self.tmp / "original.docx"; self.original.write_bytes(b"USER DATA - MUST SURVIVE")


class DiscardPartialTests(TempDirCase):
    def assert_original_intact(self):
        self.assertEqual(self.original.read_bytes(), b"USER DATA - MUST SURVIVE")

    def test_removes_only_its_own_partial_file(self):
        (self.batch / PART).write_bytes(b"half")
        (self.batch / "report.pdf").write_bytes(b"keep me")
        self.assertTrue(pol.discard_partial(str(self.batch), PART))
        self.assertFalse((self.batch / PART).exists())
        self.assertEqual((self.batch / "report.pdf").read_bytes(), b"keep me")
        self.assert_original_intact()

    def test_new_part_name_matches_the_only_removable_pattern(self):
        for _ in range(50):
            self.assertRegex(pol.new_part_name(), pol.PART_NAME)

    def test_missing_file_is_not_an_error(self):  # the normal case after a successful os.replace
        self.assertFalse(pol.discard_partial(str(self.batch), PART))

    def test_refuses_every_name_that_is_not_a_generated_part_name(self):
        victims = ["report.pdf", "original.docx", ".part-", ".part-xyz", ".part-" + "AB" * 16, ".part-" + "ab" * 16 + ".txt",
                   PART + "\n", "../original.docx", "..\\original.docx", "../batch/" + PART, "/etc/passwd", "", ".", "..",
                   "sub/" + PART, PART + "\x00", None, 5]
        for v in victims:
            (self.batch / "report.pdf").write_bytes(b"x")
            self.assertFalse(pol.discard_partial(str(self.batch), v), repr(v))
            self.assertTrue((self.batch / "report.pdf").exists(), repr(v))
            self.assert_original_intact()

    def test_traversal_in_directory_cannot_reach_other_files_by_name(self):
        # even with a part-shaped name, only a file with exactly that name in exactly that directory can go
        (self.tmp / PART).write_bytes(b"outside")
        self.assertFalse(pol.discard_partial(str(self.batch), PART))
        self.assertTrue((self.tmp / PART).exists())

    def test_refuses_directories(self):
        (self.batch / PART).mkdir()
        self.assertFalse(pol.discard_partial(str(self.batch), PART))
        self.assertTrue((self.batch / PART).is_dir())

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unavailable")
    def test_never_follows_or_removes_a_symlink(self):
        try:
            os.symlink(self.original, self.batch / PART)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation not permitted here")
        self.assertFalse(pol.discard_partial(str(self.batch), PART))
        self.assertTrue(os.path.lexists(self.batch / PART))  # the link itself is left alone
        self.assert_original_intact()

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unavailable")
    def test_refuses_a_symlinked_directory(self):
        real = self.tmp / "real"; real.mkdir(); (real / PART).write_bytes(b"x")
        link = self.tmp / "linked"
        try:
            os.symlink(real, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation not permitted here")
        self.assertFalse(pol.discard_partial(str(link), PART))
        self.assertTrue((real / PART).exists())

    def test_nonexistent_directory(self):
        self.assertFalse(pol.discard_partial(str(self.tmp / "nope"), PART))


class BatchIdTests(unittest.TestCase):
    def test_exact_32_lowercase_hex_only(self):
        good = "0123456789abcdef" * 2
        self.assertTrue(pol.BATCH_ID.match(good))
        for bad in (good + "\n", "\n" + good, good + " ", good[:-1], good + "a", good.upper(), "../" + good[3:], good[:-1] + "/", ""):
            self.assertIsNone(pol.BATCH_ID.match(bad), repr(bad))


def _zip(path: Path, members: dict, compression=zipfile.ZIP_DEFLATED):
    with zipfile.ZipFile(path, "w", compression) as z:
        for name, data in members.items():
            z.writestr(name, data)


class DocxBombTests(TempDirCase):
    def test_normal_small_docx_structure_passes_limits(self):
        p = self.tmp / "ok.docx"; _zip(p, {"word/document.xml": b"<w:document/>" * 100, "[Content_Types].xml": b"<Types/>"})
        with zipfile.ZipFile(p) as z:
            sim.check_zip_limits(z.infolist())  # must not raise

    def test_high_ratio_member_is_rejected_before_anything_is_loaded(self):
        p = self.tmp / "bomb.docx"
        _zip(p, {"word/document.xml": b"<w:document/>", "word/media/x.bin": b"\0" * (64 * 1024 * 1024)})  # ~64 MB of zeros -> ~64 KB
        self.assertLess(p.stat().st_size, 1024 * 1024)  # tiny on disk
        with self.assertRaises(sim.ExtractionError):
            sim._read_docx(str(p))

    def test_public_entry_point_reports_a_safe_reason_not_a_crash(self):
        p = self.tmp / "bomb.docx"
        _zip(p, {"word/document.xml": b"<w:document/>", "word/media/x.bin": b"\0" * (64 * 1024 * 1024)})
        with self.assertRaises(sim.ExtractionError) as cm:
            sim.extract_text(str(p))
        self.assertNotIn(str(self.tmp), str(cm.exception))  # message never leaks the path

    def test_declared_total_size_limit(self):
        class I:  # minimal ZipInfo stand-in
            def __init__(self, n, c): self.file_size, self.compress_size = n, c
        many = [I(sim.MAX_DOCX_MEMBER_BYTES - 1, sim.MAX_DOCX_MEMBER_BYTES // 2) for _ in range(4)]  # each fine, total too big
        with self.assertRaises(sim.ExtractionError):
            sim.check_zip_limits(many)

    def test_too_many_entries(self):
        class I:
            file_size, compress_size = 10, 10
        with self.assertRaises(sim.ExtractionError):
            sim.check_zip_limits([I() for _ in range(sim.MAX_DOCX_ENTRIES + 1)])

    def test_member_over_per_member_limit(self):
        class I:
            file_size, compress_size = sim.MAX_DOCX_MEMBER_BYTES + 1, sim.MAX_DOCX_MEMBER_BYTES
        with self.assertRaises(sim.ExtractionError):
            sim.check_zip_limits([I()])

    def test_large_but_legitimately_compressible_text_is_allowed(self):
        class I:  # 5 MB of text compressing 8:1 is ordinary and must not be rejected
            file_size, compress_size = 5 * 1024 * 1024, 640 * 1024
        sim.check_zip_limits([I()])

    def test_corrupt_zip_still_reports_corrupt(self):
        p = self.tmp / "bad.docx"; p.write_bytes(b"not a zip at all")
        with self.assertRaises(sim.ExtractionError):
            sim._read_docx(str(p))


class StaticTraversalTests(TempDirCase):
    def test_cannot_escape_the_static_directory(self):
        web = self.tmp / "web"; web.mkdir(); (web / "index.html").write_text("ok")
        (self.tmp / "secret.txt").write_text("secret")
        for evil in ("../secret.txt", "..%2fsecret.txt", "/../secret.txt", "a/../../secret.txt", "..\\secret.txt", "index.html\x00.png",
                     str(self.tmp / "secret.txt")):
            got = resolve_static(web, evil)
            self.assertTrue(got is None or Path(got).resolve().is_relative_to(web.resolve()), evil)
            self.assertNotEqual(got, (self.tmp / "secret.txt").resolve(), evil)
        self.assertEqual(resolve_static(web, "index.html"), (web / "index.html").resolve())


if __name__ == "__main__":
    unittest.main()
