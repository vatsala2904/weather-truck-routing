import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, searchPlaces } from "./api";

const reply = (status: number, body: unknown) =>
  vi.fn().mockResolvedValue(new Response(body === null ? "<html>502</html>" : JSON.stringify(body), { status }));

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

  it("falls back to a generic server error for unknown codes", async () => {
    expect((await failure(reply(500, { detail: "Oops" }))).kind).toBe("server");
  });
});
