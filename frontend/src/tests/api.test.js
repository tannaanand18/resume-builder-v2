import { afterEach, beforeEach, expect, test, vi } from "vitest";
import api, { API_URL, warmUpBackend } from "../services/api";

beforeEach(() => {
  localStorage.clear();
  vi.stubGlobal("fetch", vi.fn());
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("API_URL defaults to localhost Flask API", () => {
  expect(API_URL).toBe("http://localhost:5000");
});

test("api exposes get, post, put, and delete methods", () => {
  expect(typeof api.get).toBe("function");
  expect(typeof api.post).toBe("function");
  expect(typeof api.put).toBe("function");
  expect(typeof api.delete).toBe("function");
});

test("api.post sends credentials and JSON body", async () => {
  fetch.mockResolvedValueOnce({
    ok: true,
    status: 200,
    json: async () => ({ message: "Login successful" }),
  });

  const res = await api.post("/auth/login", { email: "a@b.com", password: "pw" });

  expect(res).toEqual({ data: { message: "Login successful" } });
  expect(fetch).toHaveBeenCalledWith(
    "http://localhost:5000/api/auth/login",
    expect.objectContaining({
      method: "POST",
      credentials: "include",
    })
  );
});

test("warmUpBackend pings /api/health", async () => {
  fetch.mockResolvedValueOnce({ ok: true, status: 200 });
  const ok = await warmUpBackend();
  expect(ok).toBe(true);
});
