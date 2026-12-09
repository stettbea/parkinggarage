// Cloudflare Worker: relays the Zurich PLS feed for GitHub Actions.
// pls-zh.ch blocks GitHub-hosted runners (since 2026-12-09), Cloudflare is not blocked.
// Only this one fixed URL is fetched, so the worker cannot be misused as an open proxy.
const FEED_URL = "https://www.pls-zh.ch/plsFeed/rss";

export default {
  async fetch(request) {
    if (request.method !== "GET") {
      return new Response("Method not allowed", { status: 405 });
    }
    const upstream = await fetch(FEED_URL, {
      headers: { "User-Agent": "ZHAW-student-project/1.0 (via Cloudflare Worker)" },
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: { "Content-Type": "application/xml; charset=UTF-8", "Cache-Control": "no-store" },
    });
  },
};
