import { describe, expect, it } from "vitest";
import { fileKind, folderName, folderPath } from "./files";

describe("file helpers", () => {
  it("classifies by extension for the icon only", () => {
    expect(fileKind(".JPG")).toBe("image"); expect(fileKind(".pdf")).toBe("pdf"); expect(fileKind(".docx")).toBe("document");
    expect(fileKind(".xlsx")).toBe("sheet"); expect(fileKind(".mkv")).toBe("video"); expect(fileKind("")).toBe("other");
  });
  it("extracts folder names from Windows and POSIX paths", () => {
    expect(folderName("C:\\Users\\Me\\Backup-2026\\image123.jpg")).toBe("Backup-2026");
    expect(folderName("/home/me/Project-A/photo.jpg")).toBe("Project-A");
    expect(folderName("photo.jpg")).toBe("");
    expect(folderPath("C:\\Users\\Me\\Backup-2026\\image123.jpg")).toBe("C:\\Users\\Me\\Backup-2026");
    expect(folderPath("/home/me/Project-A/photo.jpg")).toBe("/home/me/Project-A");
  });
});
