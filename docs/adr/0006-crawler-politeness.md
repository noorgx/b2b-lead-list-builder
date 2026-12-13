# 6. Crawler: plain HTTP first, browser only for JavaScript shells

Date: 2026-12-13. Status: accepted.

## Decision
- httpx async client, 8 sites at a time, one request at a time per host, at least 1 s apart (or the site's Crawl-delay).
- robots.txt read once per host; a 5xx on robots.txt means stay out.
- Retries on 429, 5xx and network errors: 3 tries, exponential backoff with jitter. Then the site is a dead letter with its last error; `leadlist dead-letters --requeue` retries later.
- Page cache with a 7-day TTL: reruns do not hit sites again.
- Playwright Chromium only when the HTML is an empty app shell (little text and a #root or #app element). A browser page load costs far more time and memory than one HTTP request.

## Numbers
300 fake sites with 40 ms latency, 4 pages each: 455 sites a minute with the 0.25 s host delay used in the benchmark (bench/results.json). With the default 1 s delay a site with 4 pages takes about 4 s.
