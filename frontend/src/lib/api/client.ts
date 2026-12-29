/** The one place the app talks to the API: adds the session, turns failures into ApiError. */

const API_URL: string = import.meta.env.VITE_API_URL || "http://localhost:8010/api";
const TOKEN_KEY = "token";

let token = localStorage.getItem(TOKEN_KEY) ?? "";
let onSessionEnded: () => void = () => {};

export function getToken(): string {
  return token;
}

export function setToken(next: string): void {
  token = next;
  if (next) localStorage.setItem(TOKEN_KEY, next);
  else localStorage.removeItem(TOKEN_KEY);
}

/** Called when the server says the session is no longer valid. */
export function onSessionEnd(handler: () => void): void {
  onSessionEnded = handler;
}

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  /** A plain object is sent as JSON; FormData is sent as a form. */
  body?: unknown;
  signal?: AbortSignal;
}

async function send(path: string, { method = "GET", body, signal }: RequestOptions = {}): Promise<Response> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  const isForm = body instanceof FormData;
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
      signal,
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError("Could not reach the server. Check your connection and try again.", 0);
  }

  // A 401 anywhere but the sign-in calls themselves means the session is over.
  if (response.status === 401 && path !== "/auth/login" && !path.startsWith("/auth/sso/")) {
    onSessionEnded();
    throw new ApiError("Your session has ended. Sign in again to continue.", 401);
  }
  if (!response.ok) throw new ApiError(await describeFailure(response), response.status);
  return response;
}

async function describeFailure(response: Response): Promise<string> {
  let detail: unknown;
  if ((response.headers.get("content-type") ?? "").includes("application/json")) {
    detail = ((await response.json().catch(() => null)) as { detail?: unknown } | null)?.detail;
  }
  if (response.status === 403 && detail === "password_change_required") {
    if (window.location.pathname !== "/change-password") window.location.assign("/change-password");
    return "Choose a new password to continue.";
  }
  if (response.status === 422) return "Some of the details entered are not valid.";
  if (typeof detail === "string" && detail) return detail;
  if (response.status >= 500) return "The server could not complete that. Try again in a moment.";
  return `The request failed (${response.status}).`;
}

async function json<T>(path: string, options?: RequestOptions): Promise<T> {
  const response = await send(path, options);
  return (await response.json()) as T;
}

function saveAs(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export const api = {
  get: <T>(path: string, signal?: AbortSignal) => json<T>(path, { signal }),
  post: <T>(path: string, body: unknown = {}) => json<T>(path, { method: "POST", body }),
  delete: <T>(path: string) => json<T>(path, { method: "DELETE" }),

  /** Download a file the server generates (the Word report). */
  async download(path: string, filename: string): Promise<void> {
    saveAs(await (await send(path)).blob(), filename);
  },

  /** Download an API reply as a JSON file. */
  async downloadJson(path: string, filename: string): Promise<void> {
    const data = await json<unknown>(path);
    saveAs(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }), filename);
  },
};
