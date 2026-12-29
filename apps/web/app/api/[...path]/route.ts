import type { NextRequest } from "next/server";
import { isIP } from "node:net";
import { classifyUpstreamFailure } from "../../../lib/upstream-diagnostics";

export const dynamic = "force-dynamic";
// CPU generation in the cloud deployment (llama.cpp on 2 Arm cores) and the Lab's two-model comparison
// can exceed 60 s. 300 s is the Vercel Hobby maximum with Fluid compute.
export const maxDuration = 300;

const forwardedRequestHeaders = [
  "accept",
  "content-type",
  "cookie",
  "origin",
  "sec-fetch-site",
  "x-csrf-token",
];
const maxBodyBytes = 16 * 1024 * 1024;

// A preview deployment always talks to the isolated staging server, whatever the project settings
// say, so testing a branch can never read or change production data.
const stagingApi = "https://scholarai-staging-api.onrender.com";

function apiAddressFor(request: NextRequest) {
  const preview = process.env.VERCEL_ENV
    ? process.env.VERCEL_ENV === "preview"
    : (request.headers.get("host") ?? "").startsWith("scholarai-git-");
  return preview ? stagingApi : process.env.API_INTERNAL_URL;
}

async function readBody(request: NextRequest) {
  if (!request.body) return undefined;
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let length = 0;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    length += value.byteLength;
    if (length > maxBodyBytes) {
      await reader.cancel();
      throw new RangeError("Request is too large");
    }
    chunks.push(value);
  }
  return Buffer.concat(chunks);
}

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const apiAddress = apiAddressFor(request);
  if (!apiAddress && process.env.NODE_ENV === "production") {
    console.error("[ScholarAI API proxy] API_INTERNAL_URL missing");
    return Response.json(
      { detail: "ScholarAI's server is temporarily unavailable. Please retry." },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
  const effectiveAddress = apiAddress || "http://127.0.0.1:8000";
  const apiOrigin = /^https?:\/\//i.test(effectiveAddress)
    ? effectiveAddress
    : `http://${effectiveAddress}`;
  const { path } = await context.params;
  if (path.some((segment) => segment === "." || segment === "..")) {
    return Response.json({ detail: "Invalid API path" }, { status: 400 });
  }
  const target = new URL(`/api/${path.map(encodeURIComponent).join("/")}`, apiOrigin);
  target.search = request.nextUrl.search;

  const headers = new Headers();
  for (const name of forwardedRequestHeaders) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  // Only enable this header on hosts whose edge overwrites the incoming client IP.
  const proxySecret = process.env.INTERNAL_PROXY_SECRET;
  const clientIpHeader = process.env.TRUSTED_CLIENT_IP_HEADER;
  const clientIp = clientIpHeader ? request.headers.get(clientIpHeader) : null;
  if (proxySecret && clientIp && isIP(clientIp)) {
    headers.set("x-scholarai-proxy-secret", proxySecret);
    headers.set("x-scholarai-client-ip", clientIp);
  }

  try {
    const upstream = await fetch(target, {
      method: request.method,
      headers,
      body: ["GET", "HEAD"].includes(request.method) ? undefined : await readBody(request),
      cache: "no-store",
      redirect: "manual",
    });

    const responseHeaders = new Headers(upstream.headers);
    for (const name of ["connection", "content-encoding", "content-length", "transfer-encoding"]) {
      responseHeaders.delete(name);
    }
    const setCookies = upstream.headers.getSetCookie();
    if (setCookies.length) {
      responseHeaders.delete("set-cookie");
      for (const cookie of setCookies) responseHeaders.append("set-cookie", cookie);
    }

    return new Response(upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: responseHeaders,
    });
  } catch (error) {
    const tooLarge = error instanceof RangeError;
    if (!tooLarge) {
      const diagnostic = classifyUpstreamFailure(error);
      console.error("[ScholarAI API proxy] upstream request failed", {
        ...diagnostic,
        path: `/api/${path.join("/")}`,
      });
    }
    return Response.json(
      {
        detail: tooLarge
          ? "Request is too large"
          : "ScholarAI's free demo server is waking up. This may take a moment. Please retry shortly.",
      },
      { status: tooLarge ? 413 : 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}

export const GET = proxy;
export const HEAD = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
