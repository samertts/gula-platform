import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { onRequest } from "../functions/api/[[path]].js";

const originalFetch = globalThis.fetch;

afterEach(() => {
  globalThis.fetch = originalFetch;
});

test("returns a non-cacheable 503 until the API origin is configured", async () => {
  const request = new Request(
    "https://gula-platform-preview.pages.dev/api/niam/workspaces",
  );

  const response = await onRequest({ request, env: {} });

  assert.equal(response.status, 503);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.deepEqual(await response.json(), {
    error: "API_NOT_CONFIGURED",
    message: "The GULA API is not connected to this preview deployment.",
  });
});

test("requires a private edge secret before proxying", async () => {
  const request = new Request(
    "https://gula-platform-preview.pages.dev/api/niam/workspaces",
  );

  const response = await onRequest({
    request,
    env: { API_ORIGIN: "https://gula-api.example.test" },
  });

  assert.equal(response.status, 503);
  assert.deepEqual(await response.json(), {
    error: "API_PROXY_NOT_SECURED",
    message: "The server-side edge proxy secret has not been configured.",
  });
});

test("rejects non-HTTPS API origins and origins containing a path", async () => {
  const request = new Request(
    "https://gula-platform-preview.pages.dev/api/niam/workspaces",
  );

  const httpResponse = await onRequest({
    request,
    env: {
      API_ORIGIN: "http://api.example.test",
      EDGE_PROXY_SECRET: "test-edge-proxy-secret-value-that-is-long-enough",
    },
  });
  const pathResponse = await onRequest({
    request,
    env: {
      API_ORIGIN: "https://api.example.test/api",
      EDGE_PROXY_SECRET: "test-edge-proxy-secret-value-that-is-long-enough",
    },
  });

  assert.equal(httpResponse.status, 500);
  assert.equal(pathResponse.status, 500);
});

test("strips the /api prefix, preserves auth headers and disables caching", async () => {
  let capturedUrl;
  let capturedInit;

  globalThis.fetch = async (url, init) => {
    capturedUrl = String(url);
    capturedInit = init;
    return new Response(JSON.stringify({ workspaces: [] }), {
      status: 200,
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": "public, max-age=300",
      },
    });
  };

  const request = new Request(
    "https://gula-platform-preview.pages.dev/api/niam/workspaces?limit=10",
    {
      headers: {
        Authorization: "Bearer test-token",
        Cookie: "session=test-session",
        Origin: "https://gula-platform-preview.pages.dev",
        "CF-Connecting-IP": "8.8.8.8",
        "X-GULA-Edge-Token": "attacker-supplied-token",
        "X-GULA-Client-IP": "203.0.113.99",
        "X-Forwarded-For": "203.0.113.99",
      },
    },
  );

  const response = await onRequest({
    request,
    env: {
      API_ORIGIN: "https://gula-api.example.test",
      EDGE_PROXY_SECRET: "test-edge-proxy-secret-value-that-is-long-enough",
    },
  });

  assert.equal(
    capturedUrl,
    "https://gula-api.example.test/niam/workspaces?limit=10",
  );
  assert.equal(capturedInit.method, "GET");
  assert.equal(capturedInit.headers.get("authorization"), "Bearer test-token");
  assert.equal(capturedInit.headers.get("cookie"), "session=test-session");
  assert.equal(
    capturedInit.headers.get("x-gula-edge-token"),
    "test-edge-proxy-secret-value-that-is-long-enough",
  );
  assert.equal(capturedInit.headers.get("x-gula-client-ip"), "8.8.8.8");
  assert.equal(capturedInit.headers.get("x-forwarded-for"), null);
  assert.equal(capturedInit.headers.get("cf-connecting-ip"), null);
  assert.equal(
    capturedInit.headers.get("origin"),
    "https://gula-platform-preview.pages.dev",
  );
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.deepEqual(await response.json(), { workspaces: [] });
});

test("removes upstream cookie Domain so browser cookies belong to Pages", async () => {
  globalThis.fetch = async () =>
    new Response("ok", {
      status: 200,
      headers: {
        "Set-Cookie":
          "gula_session=abc; Domain=gula-api.example.test; Path=/; Secure; HttpOnly; SameSite=Lax",
      },
    });

  const request = new Request(
    "https://gula-platform-preview.pages.dev/api/niam/workspaces",
  );
  const response = await onRequest({
    request,
    env: {
      API_ORIGIN: "https://gula-api.example.test",
      EDGE_PROXY_SECRET: "test-edge-proxy-secret-value-that-is-long-enough",
    },
  });

  const cookies = response.headers.getSetCookie();
  assert.equal(cookies.length, 1);
  assert.equal(cookies[0].includes("Domain="), false);
  assert.equal(cookies[0].includes("HttpOnly"), true);
});

test("rewrites same-origin API redirects to the Pages host path", async () => {
  globalThis.fetch = async () =>
    new Response(null, {
      status: 302,
      headers: {
        Location: "https://gula-api.example.test/auth/continue?step=2",
      },
    });

  const request = new Request(
    "https://gula-platform-preview.pages.dev/api/auth/login",
  );
  const response = await onRequest({
    request,
    env: {
      API_ORIGIN: "https://gula-api.example.test",
      EDGE_PROXY_SECRET: "test-edge-proxy-secret-value-that-is-long-enough",
    },
  });

  assert.equal(response.status, 302);
  assert.equal(response.headers.get("location"), "/auth/continue?step=2");
});

test("returns a non-cacheable 502 when the backend is unavailable", async () => {
  globalThis.fetch = async () => {
    throw new Error("upstream down");
  };

  const request = new Request(
    "https://gula-platform-preview.pages.dev/api/niam/workspaces",
  );
  const response = await onRequest({
    request,
    env: {
      API_ORIGIN: "https://gula-api.example.test",
      EDGE_PROXY_SECRET: "test-edge-proxy-secret-value-that-is-long-enough",
    },
  });

  assert.equal(response.status, 502);
  assert.equal(response.headers.get("cache-control"), "no-store");
});
