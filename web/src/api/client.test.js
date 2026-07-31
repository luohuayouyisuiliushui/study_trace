import { describe, expect, it, vi } from "vitest";

import { ApiError, createApiClient } from "./client";


function response(body, { status = 200, etag = null } = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json",
      ...(etag ? { ETag: etag } : {}),
    },
  });
}


describe("API client", () => {
  it.each([
    "https://example.test/api/v1/session",
    "//example.test/api/v1/session",
    "/daily-plan",
    "/api/v2/daily-plan",
    "/api/v1/../session",
  ])("rejects an out-of-bound path before bootstrapping: %s", async (path) => {
    const fetchImpl = vi.fn();
    const api = createApiClient({ fetchImpl });

    await expect(api.request(path)).rejects.toThrow("same-origin /api/v1");
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it("bootstraps one session and includes credentials", async () => {
    const fetchImpl = vi
      .fn()
      .mockResolvedValueOnce(response({ csrfToken: "csrf-1" }))
      .mockResolvedValueOnce(response({ state: "ready" }));
    const api = createApiClient({ fetchImpl });

    await api.request("/api/v1/daily-plan");

    expect(fetchImpl).toHaveBeenNthCalledWith(
      1,
      "/api/v1/session",
      expect.objectContaining({ credentials: "same-origin" }),
    );
    expect(fetchImpl).toHaveBeenNthCalledWith(
      2,
      "/api/v1/daily-plan",
      expect.objectContaining({ credentials: "same-origin" }),
    );
  });

  it("adds CSRF and If-Match only to reviewed mutations", async () => {
    const fetchImpl = vi
      .fn()
      .mockResolvedValueOnce(response({ csrfToken: "csrf-2" }))
      .mockResolvedValueOnce(response({ state: "running" }, { etag: '"next"' }));
    const api = createApiClient({ fetchImpl });

    const result = await api.request("/api/v1/timer/start", {
      method: "POST",
      etag: '"reviewed"',
      body: { stopAt: "22:10" },
    });

    const request = fetchImpl.mock.calls[1][1];
    expect(request.headers.get("X-CSRF-Token")).toBe("csrf-2");
    expect(request.headers.get("If-Match")).toBe('"reviewed"');
    expect(request.headers.get("Content-Type")).toBe("application/json");
    expect(result.etag).toBe('"next"');
  });

  it("raises ApiError and invokes the conflict callback on 409", async () => {
    const onConflict = vi.fn();
    const fetchImpl = vi
      .fn()
      .mockResolvedValueOnce(response({ csrfToken: "csrf-3" }))
      .mockResolvedValueOnce(
        response(
          {
            error: {
              code: "state_conflict",
              message: "refresh",
              details: { currentEtag: '"current"' },
              requestId: "request-1",
            },
          },
          { status: 409 },
        ),
      );
    const api = createApiClient({ fetchImpl, onConflict });

    await expect(
      api.request("/api/v1/timer/pause", {
        method: "POST",
        etag: '"stale"',
      }),
    ).rejects.toEqual(
      expect.objectContaining({
        name: "ApiError",
        status: 409,
        code: "state_conflict",
        requestId: "request-1",
      }),
    );
    expect(onConflict).toHaveBeenCalledOnce();
    expect(onConflict.mock.calls[0][0]).toBeInstanceOf(ApiError);
  });
});
