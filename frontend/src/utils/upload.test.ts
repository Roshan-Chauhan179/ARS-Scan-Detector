import { describe, expect, it } from "vitest";
import { fileKey, typeLabel, validateSelection, type FileLike } from "./upload";

const limits = { max_file_bytes: 1000, max_files: 3, max_total_bytes: 2500, blocked_extensions: [".exe", ".ps1"] };
const f = (name: string, size = 10, lastModified = 1, type = ""): FileLike => ({ name, size, type, lastModified });

describe("upload validation", () => {
  it("accepts normal files and keeps their order", () => {
    const r = validateSelection([], [f("a.txt"), f("b.pdf", 20, 1, "application/pdf")], limits);
    expect(r.accepted.map((x) => x.name)).toEqual(["a.txt", "b.pdf"]); expect(r.rejected).toEqual([]);
  });
  it("rejects blocked types (case-insensitive), empty and oversized files with a reason each", () => {
    const r = validateSelection([], [f("Setup.EXE"), f("run.ps1"), f("empty.txt", 0), f("big.bin", 1001), f("ok.txt")], limits);
    expect(r.accepted.map((x) => x.name)).toEqual(["ok.txt"]);
    expect(r.rejected.map((x) => x.reason)).toEqual([".exe files are not accepted for upload", ".ps1 files are not accepted for upload", "the file is empty", expect.stringContaining("larger than the 1000 B limit")]);
    expect(r.rejected).toHaveLength(4);
  });
  it("prevents duplicates against the current list and within one drop, but allows same name with a different size", () => {
    const existing = [f("a.txt", 10, 1)];
    const r = validateSelection(existing, [f("a.txt", 10, 1), f("a.txt", 11, 1), f("b.txt"), f("b.txt")], limits);
    expect(r.accepted.map(fileKey)).toEqual(["a.txt|11|1", "b.txt|10|1"]);
    expect(r.rejected.map((x) => x.reason)).toEqual(["already selected", "already selected"]);
  });
  it("enforces the file-count and total-size limits across existing and new files", () => {
    const r = validateSelection([f("1.txt", 10, 1), f("2.txt", 10, 1)], [f("3.txt", 10, 2), f("4.txt", 10, 3)], limits);
    expect(r.accepted).toHaveLength(1); expect(r.rejected[0].reason).toContain("at most 3 files");
    const t = validateSelection([f("x", 1000, 1), f("y", 1000, 2)], [f("z", 600, 3)], { ...limits, max_files: 10 });
    expect(t.rejected[0].reason).toContain("total size");
  });
  it("labels the file type from the extension and MIME type", () => {
    expect(typeLabel(f("Report.PDF", 1, 1, "application/pdf"))).toBe("PDF (application/pdf)");
    expect(typeLabel(f("README"))).toBe("FILE"); expect(typeLabel(f(".gitignore"))).toBe("FILE");
  });
});
