const PAGES_BASE = "https://heyitslumi.github.io/solstice-images";
const RELEASES_BASE = "https://github.com/heyitslumi/solstice-images/releases/download";

const STREAM_PATH_RE = /^\/streams\/v1\/[A-Za-z0-9._-]+(?:\/[A-Za-z0-9._-]+)*$/;
const RELEASE_PATH_RE = /^\/releases\/download\/([^/]+)\/([^/]+)$/;

function isSafeSegment(seg) {
  let decoded;
  try {
    decoded = decodeURIComponent(seg);
  } catch {
    return false;
  }
  return decoded !== "" && decoded !== "." && decoded !== ".." && !decoded.includes("/") && !decoded.includes("\\");
}

export default {
  async fetch(request) {
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method Not Allowed", {
        status: 405,
        headers: { Allow: "GET, HEAD" },
      });
    }

    const url = new URL(request.url);

    if (STREAM_PATH_RE.test(url.pathname) && !url.pathname.split("/").some((s) => s === "." || s === "..")) {
      const upstreamUrl = new URL(`${PAGES_BASE}${url.pathname}`);
      if (upstreamUrl.origin !== "https://heyitslumi.github.io" || !upstreamUrl.pathname.startsWith("/solstice-images/streams/v1/")) {
        return new Response("Not Found", { status: 404 });
      }

      const reqHeaders = new Headers();
      for (const h of ["if-none-match", "if-modified-since"]) {
        const val = request.headers.get(h);
        if (val) reqHeaders.set(h, val);
      }

      let upstream;
      try {
        upstream = await fetch(upstreamUrl.toString(), {
          method: request.method,
          headers: reqHeaders,
        });
      } catch (err) {
        console.error(JSON.stringify({ message: "upstream fetch failed", path: url.pathname, error: err instanceof Error ? err.message : String(err) }));
        return new Response("Bad Gateway", { status: 502 });
      }

      const resHeaders = new Headers();
      for (const h of ["content-type", "cache-control", "etag", "last-modified"]) {
        const val = upstream.headers.get(h);
        if (val) resHeaders.set(h, val);
      }

      const body = request.method === "HEAD" || upstream.status === 204 || upstream.status === 304 ? null : upstream.body;
      return new Response(body, {
        status: upstream.status,
        headers: resHeaders,
      });
    }

    const releaseMatch = RELEASE_PATH_RE.exec(url.pathname);
    if (releaseMatch && isSafeSegment(releaseMatch[1]) && isSafeSegment(releaseMatch[2])) {
      const target = new URL(`${RELEASES_BASE}/${releaseMatch[1]}/${releaseMatch[2]}`);
      if (target.origin !== "https://github.com" || !target.pathname.startsWith("/heyitslumi/solstice-images/releases/download/")) {
        return new Response("Not Found", { status: 404 });
      }
      return Response.redirect(target.toString(), 302);
    }

    return new Response("Not Found", { status: 404 });
  },
};
