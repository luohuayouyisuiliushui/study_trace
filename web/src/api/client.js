const MUTATION_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const API_PATH = /^\/api\/v1(?:\/|$)/;


function assertApiPath(path) {
  if (typeof path !== "string") {
    throw new TypeError("API request path must be a same-origin /api/v1 path");
  }
  const endpoint = new URL(path, globalThis.location.origin);
  if (endpoint.origin !== globalThis.location.origin || !API_PATH.test(endpoint.pathname)) {
    throw new TypeError("API request path must be a same-origin /api/v1 path");
  }
}


export class ApiError extends Error {
  constructor({ status, code, message, details = {}, requestId = null }) {
    super(message || "本地服务请求失败");
    this.name = "ApiError";
    this.status = status;
    this.code = code || "request_failed";
    this.details = details;
    this.requestId = requestId;
  }
}


async function readBody(response) {
  if (response.status === 204) {
    return null;
  }
  const contentType = response.headers.get("Content-Type") || "";
  if (contentType.includes("application/json")) {
    return response.json();
  }
  return response.text();
}


export function createApiClient({
  fetchImpl = globalThis.fetch,
  onConflict = () => {},
} = {}) {
  let csrfToken = null;
  let sessionPromise = null;
  let conflictHandler = onConflict;

  async function bootstrap() {
    if (!sessionPromise) {
      sessionPromise = fetchImpl("/api/v1/session", {
        method: "GET",
        credentials: "same-origin",
        headers: new Headers({ Accept: "application/json" }),
      })
        .then(async (response) => {
          const body = await readBody(response);
          if (!response.ok) {
            throw toApiError(response, body);
          }
          csrfToken = body.csrfToken;
          return body;
        })
        .catch((error) => {
          sessionPromise = null;
          throw error;
        });
    }
    return sessionPromise;
  }

  function toApiError(response, body) {
    const envelope = body?.error || {};
    return new ApiError({
      status: response.status,
      code: envelope.code,
      message: envelope.message || response.statusText,
      details: envelope.details,
      requestId: envelope.requestId,
    });
  }

  async function request(path, options = {}) {
    assertApiPath(path);
    await bootstrap();
    const method = String(options.method || "GET").toUpperCase();
    const headers = new Headers(options.headers || {});
    headers.set("Accept", "application/json");
    if (MUTATION_METHODS.has(method)) {
      headers.set("X-CSRF-Token", csrfToken);
    }
    if (options.etag) {
      headers.set("If-Match", options.etag);
    }

    let body = options.body;
    if (body !== undefined && body !== null && !(body instanceof FormData)) {
      headers.set("Content-Type", "application/json");
      body = JSON.stringify(body);
    }
    const response = await fetchImpl(path, {
      method,
      credentials: "same-origin",
      headers,
      ...(body === undefined ? {} : { body }),
      signal: options.signal,
    });
    const data = await readBody(response);
    if (!response.ok) {
      const error = toApiError(response, data);
      if (response.status === 409) {
        conflictHandler(error);
      }
      throw error;
    }
    return {
      data,
      etag: response.headers.get("ETag"),
      status: response.status,
    };
  }

  return {
    bootstrap,
    request,
    setConflictHandler(handler) {
      conflictHandler = typeof handler === "function" ? handler : () => {};
    },
  };
}


export const api = createApiClient();
