import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, TIMEOUT_MS, searchPlaces } from "./api";

const reply = (status: number, body: unknown) =>
  vi.fn().mockResolvedValue(
    body === null
      ? new Response("<html>502</html>", { status, headers: { "Content-Type": "text/html" } })
      : new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
  );

async function failure(fetchMock: ReturnType<typeof vi.fn>): Promise<ApiError> {
  vi.stubGlobal("fetch", fetchMock);
  try {
    await searchPlaces("Boise");
  } catch (error) {
    return error as ApiError;
  }
  throw new Error("expected the request to fail");
}

describe("API errors", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("keeps the server's kind and message", async () => {
    const error = await failure(reply(502, { detail: "No route was found between these places.", code: "no_route" }));
    expect(error).toBeInstanceOf(ApiError);
    expect(error.kind).toBe("no_route");
    expect(error.message).toBe("No route was found between these places.");
  });

  it("treats validation errors as input problems", async () => {
    expect((await failure(reply(400, { detail: "Load weight can't be negative.", code: "input" }))).kind).toBe("input");
  });

  it("treats a host error page or a dropped connection as offline, so the app retries", async () => {
    expect((await failure(reply(502, null))).kind).toBe("offline");
    expect((await failure(vi.fn().mockRejectedValue(new TypeError("Failed to fetch")))).kind).toBe("offline");
  });

  it("never accepts a 200 that isn't JSON as data", async () => {
    expect((await failure(reply(200, null))).kind).toBe("offline");
  });

  it("gives up on a request that hangs", async () => {
    vi.useFakeTimers();
    const hang = vi.fn(
      (_url: string, init: RequestInit) =>
        new Promise((_resolve, reject) => init.signal?.addEventListener("abort", () => reject(init.signal?.reason))),
    );
    const pending = failure(hang);
    await vi.advanceTimersByTimeAsync(TIMEOUT_MS.places + 1);
    const error = await pending;
    vi.useRealTimers();
    expect(error.kind).toBe("offline");
    expect(error.message).toBe("The server took too long to answer.");
  });

  it("falls back to a generic server error for unknown codes", async () => {
    expect((await failure(reply(500, { detail: "Oops" }))).kind).toBe("server");
  });
});
