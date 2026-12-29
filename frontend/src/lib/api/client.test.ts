import { httpError, mockApi } from "@/test/render";

import { api, ApiError, getToken, onSessionEnd, setToken } from "./client";

afterEach(() => {
  setToken("");
  onSessionEnd(() => {});
});

describe("api client", () => {
  it("sends the session with each request, and JSON bodies as JSON", async () => {
    setToken("abc");
    mockApi({ "POST /things": ({ body }) => ({ got: body }) });
    await expect(api.post("/things", { a: 1 })).resolves.toEqual({ got: { a: 1 } });
    const [, init] = vi.mocked(fetch).mock.calls[0]!;
    expect(init?.headers).toMatchObject({ Authorization: "Bearer abc", "Content-Type": "application/json" });
  });

  it("sends a form as a form, leaving the content type to the browser", async () => {
    mockApi({ "POST /upload": () => ({ ok: true }) });
    const form = new FormData();
    form.append("title", "x");
    await api.post("/upload", form);
    const [, init] = vi.mocked(fetch).mock.calls[0]!;
    expect(init?.body).toBe(form);
    expect(init?.headers).not.toHaveProperty("Content-Type");
  });

  it("reports the server's own explanation when a request is refused", async () => {
    mockApi({
      "POST /things": () => {
        throw httpError(400, "Notes are required for reject/escalate decisions.");
      },
    });
    await expect(api.post("/things")).rejects.toMatchObject({ status: 400, message: "Notes are required for reject/escalate decisions." });
  });

  it("does not show internals for a server error", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("Traceback (most recent call last)…", { status: 500 })));
    await expect(api.get("/things")).rejects.toMatchObject({ status: 500, message: "The server could not complete that. Try again in a moment." });
  });

  it("ends the session when the server no longer accepts it", async () => {
    setToken("stale");
    const ended = vi.fn(() => setToken(""));
    onSessionEnd(ended);
    mockApi({
      "GET /things": () => {
        throw httpError(401, "Not authenticated");
      },
    });
    await expect(api.get("/things")).rejects.toBeInstanceOf(ApiError);
    expect(ended).toHaveBeenCalledOnce();
    expect(getToken()).toBe("");
  });

  it("treats a wrong password as a wrong password, not as an ended session", async () => {
    const ended = vi.fn();
    onSessionEnd(ended);
    mockApi({
      "POST /auth/login": () => {
        throw httpError(401, "Incorrect email or password.");
      },
    });
    await expect(api.post("/auth/login", {})).rejects.toMatchObject({ message: "Incorrect email or password." });
    expect(ended).not.toHaveBeenCalled();
  });

  it("explains a dropped connection in plain words", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
    await expect(api.get("/things")).rejects.toMatchObject({ status: 0, message: "Could not reach the server. Check your connection and try again." });
  });
});
