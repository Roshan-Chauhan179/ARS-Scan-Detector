import { afterEach, describe, expect, it, vi } from "vitest";
import { _req, api, ApiError } from "./api";

const ok = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("sends every folder of a multi-folder scan in one request", async () => {
    const f = vi.fn(() => ok({ id: 1 }, 202)); vi.stubGlobal("fetch", f);
    await api.createScan({ root_folders: ["C:\\A", "D:\\B"], recursive: true, extensions: [], excluded_dirs: [] });
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/scans"); expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string).root_folders).toEqual(["C:\\A", "D:\\B"]);
  });

  it("always sends confirm:true only through the explicit confirm call", async () => {
    const f = vi.fn(() => ok({})); vi.stubGlobal("fetch", f);
    await api.preview({ scan_id: 1, file_ids: [2] });
    await api.confirm({ scan_id: 1, file_ids: [2] });
    const bodies = f.mock.calls.map((c) => JSON.parse(((c as unknown as [string, RequestInit])[1]).body as string));
    expect(bodies[0].confirm).toBeUndefined(); expect(bodies[1].confirm).toBe(true);
  });

  it("encodes search text and passes the score filter for similarity groups", async () => {
    const f = vi.fn(() => ok({ run_id: 3, total: 0, items: [] })); vi.stubGlobal("fetch", f);
    await api.similarityGroups(3, 10, 20, "q&a 100%", 0.8);
    expect((f.mock.calls[0] as unknown as [string])[0]).toBe("/api/similarity/3/groups?limit=10&offset=20&min_score=0.8&q=q%26a%20100%25");
  });

  it("starts similarity with a 0..1 threshold", async () => {
    const f = vi.fn(() => ok({ id: 9 }, 202)); vi.stubGlobal("fetch", f);
    await api.startSimilarity(4, 0.85);
    expect(JSON.parse(((f.mock.calls[0] as unknown as [string, RequestInit])[1]).body as string)).toEqual({ scan_id: 4, threshold: 0.85 });
  });

  it("turns backend error bodies into ApiError with the message and field details", async () => {
    vi.stubGlobal("fetch", () => ok({ error: { code: 422, message: "Validation failed", details: [{ field: "body.threshold", message: "too small" }] } }, 422));
    const e = await api.startSimilarity(1, 0.1).catch((x) => x);
    expect(e).toBeInstanceOf(ApiError); expect(e.status).toBe(422); expect(e.message).toBe("Validation failed"); expect(e.details).toHaveLength(1);
  });

  it("explains a bare 5xx (no JSON body, e.g. a dev-proxy failure) instead of showing only the status text", async () => {
    vi.stubGlobal("fetch", () => Promise.resolve(new Response("", { status: 500, statusText: "Internal Server Error" })));
    const e = await api.duplicates(25, 0).catch((x: unknown) => x);
    expect(e).toBeInstanceOf(ApiError);
    if (!(e instanceof ApiError)) throw new Error("expected an ApiError");
    expect(e.status).toBe(500); expect(e.message).toMatch(/HTTP 500 without details/); expect(e.message).toMatch(/alembic upgrade head/);
  });

  it("keeps the backend's own error message for a 5xx that has a JSON error body", async () => {
    vi.stubGlobal("fetch", () => ok({ error: { code: 500, message: "Database error" } }, 500));
    const e = await api.duplicates(25, 0).catch((x: unknown) => x);
    if (!(e instanceof ApiError)) throw new Error("expected an ApiError");
    expect(e.status).toBe(500); expect(e.message).toBe("Database error");
  });

  it("reports an unreachable backend as status 0", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("fetch failed")));
    const e = await api.health().catch((x) => x);
    expect(e).toBeInstanceOf(ApiError); expect(e.status).toBe(0); expect(e.message).toMatch(/not reachable/);
  });

  it("ends a request that never answers with a status 0 error instead of hanging", async () => {
    vi.stubGlobal("fetch", (_u: string, init: RequestInit) => new Promise((_res, rej) => { init.signal!.addEventListener("abort", () => rej(new DOMException("aborted", "AbortError"))); }));
    const e = await _req("/api/health", undefined, 50).catch((x) => x);
    expect(e).toBeInstanceOf(ApiError);
    if (!(e instanceof ApiError)) throw new Error("expected an ApiError"); // type guard: narrows `unknown` for the checks below
    expect(e.status).toBe(0); expect(e.message).toMatch(/did not respond/);
  });

  it("returns a normalized dashboard even when the backend omits newer fields", async () => {
    vi.stubGlobal("fetch", () => ok({ has_data: false }));
    const d = await api.dashboard();
    expect(d.has_data).toBe(false); expect(d.storage_by_type).toEqual([]); expect(d.totals.scans).toBe(0);
  });

  it("cleanup: preview never sends confirm, confirm always does, search text is encoded", async () => {
    const f = vi.fn(() => ok({ scan_id: 1, kind: "junk", total: 0, total_bytes: 0, items: [] })); vi.stubGlobal("fetch", f);
    await api.cleanupItems("junk", 25, 50, "a b&c", "name");
    await api.cleanupPreview({ scan_id: 1, item_ids: [4] });
    await api.cleanupConfirm({ scan_id: 1, item_ids: [4] });
    const calls = f.mock.calls as unknown as [string, RequestInit][];
    expect(calls[0][0]).toBe("/api/cleanup/items?kind=junk&limit=25&offset=50&sort=name&q=a%20b%26c");
    expect(calls[1][0]).toBe("/api/cleanup/preview"); expect(JSON.parse(calls[1][1].body as string).confirm).toBeUndefined();
    expect(calls[2][0]).toBe("/api/cleanup/confirm"); expect(JSON.parse(calls[2][1].body as string).confirm).toBe(true);
  });
});
