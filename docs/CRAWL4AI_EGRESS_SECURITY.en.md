# Crawl4AI egress isolation

Generic public web pages are acquired only through the pinned Crawl4AI version (currently 0.9.5). It runs inside the existing RQ worker. There is no separate browser microservice. Public X posts are routed by URL type to the single FxEmbed v2 adapter and are not a Crawl4AI fallback.

## Network boundary

- Crawl4AI/Chromium uses a per-job `CrawlEgressProxy`. Browser request hooks and the proxy validate every target; there is no direct-network fallback.
- The proxy resolves the destination and rejects loopback, private, link-local, reserved, and mixed public/private DNS answers, then connects to the validated IP to avoid a second lookup.
- Chromium is started so it cannot bypass the loopback proxy, QUIC, or Service Workers. HTTP is limited to public port 80; HTTPS CONNECT to 443; POST and downloads are denied.
- Redirects, iframes, scripts, XHR, fonts, and images go through the same policy. The browser context has no cookies, login state, or model keys.
- Request bytes, body size, timeouts, per-host spacing, and page budgets are capped. `robots.txt` is read first; if the policy cannot be confirmed, acquisition fails closed.
- Crawl4AI state is stored under the application derived-data directory (`.crawl4ai`), not the operator home directory.

## Verification boundary

Automated tests cover private HTTP denial, mixed DNS denial, byte budgets, and Chromium subresource access to localhost. Cross-origin redirects to private addresses still need separate live acceptance; do not describe SSRF protection as complete for every external redirect case until that work is done.

Page bodies are untrusted. The system does not execute page instructions, bypass logins, use stealth/CAPTCHA evasion, or invoke Crawl4AI’s built-in LLM extraction strategies.
