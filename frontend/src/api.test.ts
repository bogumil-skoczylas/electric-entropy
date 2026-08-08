import { afterEach, describe, expect, it, vi } from "vitest";
import { listCategories, listManufacturers, search } from "./api";

function mockFetchOnce(body: unknown, ok = true, status = 200) {
  const fetchMock = vi.fn().mockResolvedValue({
    ok,
    status,
    json: async () => body,
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("search", () => {
  it("builds the query string from provided params and returns parsed results", async () => {
    const fetchMock = mockFetchOnce([{ catalog_number: "NO-10316" }]);

    const results = await search({ q: "rna kit", manufacturer: "NovaGen Labs" });

    expect(results).toEqual([{ catalog_number: "NO-10316" }]);
    const calledUrl = fetchMock.mock.calls[0][0] as string;
    expect(calledUrl).toContain("/search?");
    expect(calledUrl).toContain("q=rna+kit");
    expect(calledUrl).toContain("manufacturer=NovaGen+Labs");
  });

  it("omits empty/undefined params from the query string", async () => {
    const fetchMock = mockFetchOnce([]);

    await search({});

    const calledUrl = fetchMock.mock.calls[0][0] as string;
    expect(calledUrl.endsWith("/search?")).toBe(true);
  });

  it("throws when the response is not ok", async () => {
    mockFetchOnce({}, false, 500);

    await expect(search({ q: "x" })).rejects.toThrow("500");
  });
});

describe("listManufacturers / listCategories", () => {
  it("returns an empty array instead of throwing when the request fails", async () => {
    mockFetchOnce({}, false, 500);
    expect(await listManufacturers()).toEqual([]);

    mockFetchOnce({}, false, 500);
    expect(await listCategories()).toEqual([]);
  });

  it("returns parsed JSON on success", async () => {
    mockFetchOnce(["NovaGen Labs"]);
    expect(await listManufacturers()).toEqual(["NovaGen Labs"]);
  });
});
