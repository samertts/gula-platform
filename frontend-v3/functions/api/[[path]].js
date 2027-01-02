const noStoreHeaders = {
  "Cache-Control": "no-store",
  "CDN-Cache-Control": "no-store",
  "Content-Type": "application/json; charset=utf-8",
};

function jsonError(status, code, message) {
  return new Response(JSON.stringify({ error: code, message }), {
    status,
    headers: noStoreHeaders,
  });
}

/**
 * Same-origin API gateway for the Cloudflare Pages frontend.
 *
 * API_ORIGIN must be an HTTPS origin only, for example:
 * https://gula-api.example.altare.app
 *
 * Browser requests to /api/niam/... are forwarded to /niam/... on that origin.
 * The Pages preview returns 503 until API_ORIGIN and EDGE_PROXY_SECRET are configured.
 */
export async function onRequest({ request, env }) {
  if (!env?.API_ORIGIN) {
    return jsonError(
      503,
      "API_NOT_CONFIGURED",
      "The GULA API is not connected to this preview deployment.",
    );
  }

  if (!env.EDGE_PROXY_SECRET || env.EDGE_PROXY_SECRET.length < 32) {
    return jsonError(
      503,
      "API_PROXY_NOT_SECURED",
      "The server-side edge proxy secret has not been configured.",
    );
  }

  let apiOrigin;
  try {
    apiOrigin = new URL(env.API_ORIGIN);
  } catch {
    return jsonError(500, "API_ORIGIN_INVALID", "The API origin is invalid.");
  }

  if (
    apiOrigin.protocol !== "https:" ||
    apiOrigin.pathname !== "/" ||
    apiOrigin.search ||
    apiOrigin.hash ||
    apiOrigin.username ||
    apiOrigin.password
  ) {
    return jsonError(
      500,
      "API_ORIGIN_INVALID",
      "API_ORIGIN must be an HTTPS origin without credentials or a path.",
    );
  }

  const incomingUrl = new URL(request.url);
  const apiPath = incomingUrl.pathname.replace(/^\/api(?=\/|$)/, "") || "/";
  const upstreamUrl = new URL(
    `${apiPath}${incomingUrl.search}`,
    apiOrigin.origin,
  );

  const headers = new Headers(request.headers);
  headers.delete("host");
  headers.delete("content-length");
  headers.delete("x-gula-edge-token");
  headers.delete("x-gula-client-ip");
  headers.delete("x-forwarded-for");
  headers.delete("x-real-ip");
  headers.delete("cf-connecting-ip");
  headers.set("x-forwarded-host", incomingUrl.host);
  headers.set("x-forwarded-proto", "https");
  headers.set("x-gula-edge-token", env.EDGE_PROXY_SECRET);
  const visitorIp = request.headers.get("cf-connecting-ip");
  if (visitorIp) headers.set("x-gula-client-ip", visitorIp);

  const init = {
    method: request.method,
    headers,
    redirect: "manual",
  };

  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = request.body;
  }

  let upstream;
  try {
    upstream = await fetch(upstreamUrl, init);
  } catch {
    return jsonError(
      502,
      "API_UPSTREAM_UNAVAILABLE",
      "The GULA API could not be reached.",
    );
  }

  const responseHeaders = new Headers(upstream.headers);
  responseHeaders.set("Cache-Control", "no-store");
  responseHeaders.set("CDN-Cache-Control", "no-store");

  // Cookies must be host-only on the Pages origin, not scoped to the Altare host.
  if (typeof upstream.headers.getSetCookie === "function") {
    const cookies = upstream.headers.getSetCookie();
    if (cookies.length > 0) {
      responseHeaders.delete("set-cookie");
      for (const cookie of cookies) {
        responseHeaders.append(
          "set-cookie",
          cookie.replace(/;\s*Domain=[^;]+/i, ""),
        );
      }
    }
  }

  // Keep same-origin API redirects on the Pages hostname.
  const location = responseHeaders.get("location");
  if (location) {
    try {
      const redirectUrl = new URL(location, upstreamUrl);
      if (redirectUrl.origin === apiOrigin.origin) {
        responseHeaders.set(
          "location",
          `${redirectUrl.pathname}${redirectUrl.search}${redirectUrl.hash}`,
        );
      }
    } catch {
      // Preserve a non-URL Location header unchanged.
    }
  }

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeaders,
  });
}
