# Launch Pack — Agent Web-Data API Benchmark v1

All numbers below come strictly from the clean v1 live dataset (`results/v1-2026-12-25-clean/summary.json`, 455 pre-exhaustion attempts across 35 unique domains, run 2026-12-25).

Core numbers snapshot:
- Firecrawl: 86.7% (91/105), p50 3,140 ms / p95 10,510 ms, 2.13× token overhead, 0 truncated, $1.270 / 1k effective
- ScraperAPI (round 1 only, n=35 before free-trial exhaustion in round 2): 74.3% (26/35), p50 14,876 ms / p95 38,937 ms, 3.41× overhead, 0 truncated, $4.900 / 1k (Hobby render=true)
- Exa Contents (`maxAgeHours: 0`, round-robin): 66.7% (70/105), p50 1,355 ms / p95 6,640 ms, 0.94× overhead, 3 truncated (`pypi-httpx`), $1.500 / 1k effective
- Jina Reader (`X-No-Cache: true`): 64.8% (68/105), p50 4,095 ms / p95 17,767 ms, 1.85× overhead, 0 truncated, $0.438 / 1k effective
- Tavily Extract: 53.3% (56/105), p50 708 ms / p95 1,926 ms, 1.20× overhead, 0 truncated, $3.000 / 1k effective

## Vendor Contacts & Affiliate Portals

| Vendor | Affiliate / Partner Portal | Contact Email | Notes |
| --- | --- | --- | --- |
| ScraperAPI | https://www.scraperapi.com/affiliates/ | via portal | 50% recurring, Payoneer supported (verified via affterms) |
| Oxylabs | https://oxylabs.io/affiliates | via portal | 50% up to $2,000/client, Wire/PayPal (verified via affterms) |
| Firecrawl | https://partners.dub.co/firecrawl | `help@firecrawl.com`, `deployment@firecrawl.dev` | Verify Dub payout rails & billing on failed attempts |
| Exa | https://exa.ai/partners | `partnerships@exa.ai`, `sales@exa.ai` | Flag `pypi-httpx` truncation & ask about rev-share |
| Tavily | https://tavily.com/partners | `support@tavily.com`, `sales@tavily.com` | Ask about cache-bypass param & partner program |
| Jina Reader | https://jina.ai/reader/ | `support@jina.ai` | Flag arXiv author stripping & ask about partner/sponsor |
| Decodo | https://decodo.com/scraping-api | `partnerships@decodo.com` | Request trial key for v2 + Impact/Payoneer link |

## 1. Post for r/webscraping

**Title:** I benchmarked 5 URL-to-Markdown APIs on 35 unique domains (455 live calls) — default caching and stripped metadata skew results way more than expected

**Body:**

OpenRouter's 2026 State of AI report just confirmed agents drive 79% of LLM tokens and call tools in 80% of requests — with 91% of input tokens now cached, the fresh uncached tool payloads (fetched web pages) cost ~8× more per token and get re-read across 100+ turn loops. Yet most scraper comparisons still test HTTP 200 or mix cached responses with live crawls.

So I built a small reproducible benchmark focused on URL-to-Markdown extraction for AI agents.

**Setup:**
- 35 unique domains (eTLD+1), 5 categories × 7 URLs: static docs, true CSR SPA shells (plain HTTP 200 with ≤72 chars text), anti-bot/Cloudflare (403/429 on direct HTTP), e-commerce storefronts, and forums/catalogs.
- Round-robin order (`a1` across all URLs, then `a2`, then `a3`) so repeated calls don't hit short-window caches.
- Cache bypass enabled where documented: Firecrawl `maxAge: 0`, Jina `X-No-Cache: true`, Exa `maxAgeHours: 0` (the deprecated `livecrawl: "always"` caused our pilot `a2`/`a3` latency to drop from 1,250 ms to 614 ms; switching to `maxAgeHours: 0` + round-robin gave 87 `crawled` vs 1 `cached`).
- Success rule: HTTP 2xx, no block-page challenge, and 100% of pre-registered evergreen body anchors matched.
- Latency (`p50`/`p95`) and token overhead (`tiktoken o200k_base` vs 15 cleaned direct-HTTP baselines) are computed **strictly on successful calls**.

**Results (2026-12-25):**

| Provider | Success | p50 / p95 (ok) | Token Overhead | Eff. $/1k |
|---|---|---|---|---|
| Firecrawl | 86.7% (91/105) | 3,140 / 10,510 ms | 2.13× | $1.270 |
| ScraperAPI (round 1, n=35)* | 74.3% (26/35) | 14,876 / 38,937 ms | 3.41× | $4.900 |
| Exa Contents | 66.7% (70/105) | 1,355 / 6,640 ms | 0.94× (3 trunc) | $1.500 |
| Jina Reader | 64.8% (68/105) | 4,095 / 17,767 ms | 1.85× | $0.438 |
| Tavily Extract | 53.3% (56/105) | 708 / 1,926 ms | 1.20× | $3.000 |

\*ScraperAPI completed all 35 unique URLs in round 1 before its free-trial credits exhausted on attempt 43 (rounds 2–3 excluded so exhausted-quota 403s don't distort success rate).

**Category breakdown (success %):**
- Docs: Firecrawl 100%, ScraperAPI 100%, Exa 100%, Jina 86%, Tavily 86%
- SPA / CSR: Jina 95%, ScraperAPI 86%, Firecrawl 71%, Exa 43%, Tavily 29%
- Anti-bot / CF: Firecrawl 81%, Exa 48%, ScraperAPI 43%, Tavily 29%, Jina 24%
- E-commerce: Firecrawl 81%, Jina 62%, ScraperAPI 57%, Exa 43%, Tavily 43%
- Forums/Catalogs: Firecrawl 100%, Exa 100%, ScraperAPI 86%, Tavily 81%, Jina 57%

**Three surprises from inspecting raw outputs:**
1. **Default caching distorts benchmarks badly:** Jina without `X-No-Cache` looked ~4× faster in our pilot (0.8 s vs 3.6–4.1 s). Exa's deprecated `livecrawl` param hit a 60-second cache window when called sequentially.
2. **Low token count can hide silent truncation:** Exa had the cleanest median ratio (0.94×), but truncated `pypi.org/project/httpx/` down to 1,847 vs 3,778 baseline tokens (0.49×) on all 3 attempts.
3. **Reader stripping can drop key page metadata:** Jina stripped the authors list from the `arXiv:1706.03762` abstract body (moving the title into its `Title:` header outside Markdown Content).

Raw JSON/CSV, baselines, and full methodology: https://robert-nasyrov.github.io/agent-webdata-bench/ | https://github.com/robert-nasyrov/agent-webdata-bench

Open to critique — especially on adding Oxylabs, Decodo, Bright Data, and a self-hosted Crawl4AI baseline in v2. What sites or failure modes should I add next?

## 2. Post for r/AI_Agents / r/LocalLLaMA

**Title:** Benchmarking URL-to-Markdown APIs for AI agent tool calls: latency, token bloat, and real cost per 1k clean pages (455 live tests)

**Body:**

OpenRouter's State of AI 2026 report (3.13 quadrillion tokens) highlighted a brutal detail for agent builders: agents now account for 79% of tokens, 99% of their tokens are input, and 91% are already served from prompt cache. That means fresh uncached tool-call outputs — scraped web pages — sit in the expensive 9% (~8× the cost of cached tokens) and get re-read over an average 112-turn session. Feeding a 3.4× bloated scrape or a Cloudflare challenge page burns real budget even after token prices dropped 84%.

I ran a reproducible live benchmark across **35 unique domains** (docs, real CSR SPAs, Cloudflare/anti-bot, e-commerce, forums/catalogs) measuring success rate, **success-only** `p50`/`p95` latency, `token_overhead` against 15 cleaned HTML baselines (`o200k_base`), truncation rate, and effective cost per 1,000 successful pages.

Short version of the trade-offs (2026-12-25, free-tier live calls):
- **Best all-around reliability:** Firecrawl — **86.7%** (81% on anti-bot & e-commerce, 100% docs/forums), 3.1 s p50, 2.13× token overhead, **$1.27 / 1k** effective (failed calls not billed).
- **Cheapest per 1k clean pages & best CSR:** Jina Reader — **$0.438 / 1k** effective, **95%** on CSR SPAs, 1.85× overhead, 4.1 s p50 — weak on anti-bot (24%).
- **Best token hygiene:** Exa Contents — **0.94×** overhead, 1.36 s p50 (forced fresh `maxAgeHours: 0`), 66.7% overall — note 3 truncated calls on PyPI (`0.49×`).
- **Fastest tool-call latency:** Tavily Extract — **708 ms p50 / 1,926 ms p95**, 1.20× overhead — weaker on SPAs & anti-bot (29% each), **$3.00 / 1k** effective.
- **ScraperAPI (`render=true`, round 1 only n=35):** 74.3%, 14.9 s p50, 3.41× overhead, $4.90 / 1k on Hobby tier.

Full table, category heatmap, raw `attempts.csv`, and `llms.txt`: https://robert-nasyrov.github.io/agent-webdata-bench/

Just like OpenRouter moved from naive sticker-price routing to composite Routing Cost (effective cost + latency + reliability), web-data APIs benefit from waterfall routing: hit a fast/cheap extractor first, escalate to a heavier anti-bot renderer only on failure. Happy to share the scripts if anyone wants to re-run this on their own domain list.

## 3. Ready-to-Send Emails (7 Vendors)

### 3.1 ScraperAPI (portal: https://www.scraperapi.com/affiliates/)

**Subject:** Data check & v2 test credits — ScraperAPI in Agent Web-Data Benchmark v1

Hi ScraperAPI Team,

I just published v1 of **Agent Web-Data Benchmark**, an open, reproducible URL-to-Markdown benchmark for AI agents across 35 unique domains: https://robert-nasyrov.github.io/agent-webdata-bench/

How ScraperAPI scored on round 1 (`render=true&output_format=markdown`, Hobby basis $4.90/1k, failed requests not billed):
- Success rate: **74.3% (26/35)** — 100% docs, 86% CSR SPAs, 86% forums, 57% e-commerce, 43% anti-bot/Cloudflare
- p50 / p95 (success only): 14,876 ms / 38,937 ms
- Median token overhead vs. 15 clean baselines: 3.41× (0 truncated)

Note: rounds 2–3 hit free-trial credit exhaustion after attempt 42, so I excluded those 403s transparently and reported round 1 only.

Could you confirm if the request parameters/pricing basis look fair, and share a small monthly benchmark credit top-up so v2 includes all 3 full rounds? I am also applying to your affiliate program (Payoneer payout).

Best,
Robert
https://robert-nasyrov.github.io/agent-webdata-bench/ | https://github.com/robert-nasyrov/agent-webdata-bench

### 3.2 Oxylabs (portal: https://oxylabs.io/affiliates)

**Subject:** Unblocking Oxylabs Web API in Agent Web-Data Benchmark v2

Hi Oxylabs Team,

I just published v1 of **Agent Web-Data Benchmark** (35 unique domains, raw CSV/JSON public): https://robert-nasyrov.github.io/agent-webdata-bench/

I integrated your Web API endpoint (`POST webapi.oxylabs.io/v1/scrape`, `output=["markdown"]`, `run_js=true`) and verified Bearer auth, but my free account returned `429 QUOTA_EXCEEDED` on the first smoke call. Because of that, Oxylabs is listed as pending for v2.

Could you enable a small monthly test quota (around 500–1,000 requests/mo) so Oxylabs appears in the weekly v2 comparison alongside Firecrawl, Exa, Jina, Tavily, and ScraperAPI? I am also applying to your affiliate program (Wire payout).

Best,
Robert
https://robert-nasyrov.github.io/agent-webdata-bench/ | https://github.com/robert-nasyrov/agent-webdata-bench

### 3.3 Firecrawl (`help@firecrawl.com` / `deployment@firecrawl.dev`, portal: https://partners.dub.co/firecrawl)

**Subject:** Quick data check — Firecrawl ranked #1 (86.7%) in Agent Web-Data Benchmark v1

Hi Firecrawl Team,

I just launched v1 of **Agent Web-Data Benchmark**, a live reproducible URL-to-Markdown benchmark across 35 unique domains: https://robert-nasyrov.github.io/agent-webdata-bench/

Firecrawl took #1 overall reliability on our 2026-12-25 run (`maxAge: 0`, Hobby basis $1.27/1k, failed attempts not billed):
- Success rate: **86.7% (91/105)** — 100% docs & forums, 81% anti-bot & e-commerce, 71% CSR SPAs
- p50 / p95 (success only): 3,140 ms / 10,510 ms
- Median token overhead vs. 15 clean baselines: 2.13× (0 truncated)

Two quick asks:
1. Please flag anything inaccurate in our pricing basis, `maxAge: 0` config, or billing-on-failure flag.
2. We're signing up on `partners.dub.co/firecrawl` — can you confirm whether Dub supports Payoneer/Wire payouts for non-US partners, and whether small monthly benchmark credits are available as we scale to 50+ domains?

Best,
Robert
https://robert-nasyrov.github.io/agent-webdata-bench/ | https://github.com/robert-nasyrov/agent-webdata-bench

### 3.4 Exa (`partnerships@exa.ai`, portal: https://exa.ai/partners)

**Subject:** Data check (`maxAgeHours: 0` + PyPI truncation note) — Agent Web-Data Benchmark v1

Hi Exa Team,

I just published v1 of **Agent Web-Data Benchmark** (35 unique domains, raw CSV/JSON public): https://robert-nasyrov.github.io/agent-webdata-bench/

How Exa Contents scored (`maxAgeHours: 0`, round-robin, 87 `crawled` / 1 `cached`, basis $1.00/1k nominal):
- Success rate: **66.7% (70/105)** — 100% docs & forums, 48% anti-bot, 43% SPAs & e-commerce
- p50 / p95 (success only): 1,355 ms / 6,640 ms
- Median token overhead: **0.94×** (cleanest in the benchmark) — note: `pypi.org/project/httpx/` was truncated to 1,847 vs 3,778 baseline tokens (0.49×) across all 3 attempts.

Two quick asks:
1. Let me know if there's a recommended parameter to avoid truncating longer PyPI/README pages, and confirm whether failed/empty URLs are billed.
2. Do you offer an affiliate/rev-share program (with Payoneer, Wire, or USDT payouts) for independent benchmarks?

Best,
Robert
https://robert-nasyrov.github.io/agent-webdata-bench/ | https://github.com/robert-nasyrov/agent-webdata-bench

### 3.5 Jina AI (`support@jina.ai`)

**Subject:** Data check (arXiv metadata stripping note) — Agent Web-Data Benchmark v1

Hi Jina Team,

I just published v1 of **Agent Web-Data Benchmark** (35 unique domains, raw CSV/JSON public): https://robert-nasyrov.github.io/agent-webdata-bench/

How Jina Reader scored (`X-No-Cache: true`, $0.05/1M tokens basis):
- Success rate: **64.8% (68/105)** — **95% on CSR SPAs** (#1 in category), 86% docs, 62% e-commerce, 57% forums, 24% anti-bot
- p50 / p95 (success only): 4,095 ms / 17,767 ms
- Effective cost / 1k successful pages: **$0.438** (lowest in the benchmark)

One concrete bug report you may find useful: on `arxiv.org/abs/1706.03762`, Reader stripped the author list (`Ashish Vaswani...`) from the Markdown body and moved the title outside `Markdown Content:`, causing recall=0.0 across all 3 calls.

Do you have a partner/affiliate program or sponsorship option for keeping Jina in our weekly 50+ domain v2 runs?

Best,
Robert
https://robert-nasyrov.github.io/agent-webdata-bench/ | https://github.com/robert-nasyrov/agent-webdata-bench

### 3.6 Tavily (`support@tavily.com` / `sales@tavily.com`, portal: https://tavily.com/partners)

**Subject:** Data check (cache-bypass param & partner program) — Agent Web-Data Benchmark v1

Hi Tavily Team,

I just published v1 of **Agent Web-Data Benchmark** (35 unique domains, raw CSV/JSON public): https://robert-nasyrov.github.io/agent-webdata-bench/

How Tavily Extract scored (`extract_depth=basic`, PAYG basis $1.60/1k nominal):
- Success rate: **53.3% (56/105)** — 86% docs, 81% forums, 43% e-commerce, 29% SPAs & anti-bot
- p50 / p95 (success only): **708 ms / 1,926 ms** (fastest in the benchmark)
- Median token overhead: 1.20× (0 truncated)

Quick questions:
1. Does `/extract` expose a cache-bypass flag, and should v2 also test `extract_depth=advanced` separately? Also, are failed URLs billed?
2. Does your partner program offer recurring affiliate links (Payoneer/Wire/USDT) for developer benchmark sites?

Best,
Robert
https://robert-nasyrov.github.io/agent-webdata-bench/ | https://github.com/robert-nasyrov/agent-webdata-bench

### 3.7 Decodo (`partnerships@decodo.com`)

**Subject:** Adding Decodo Web Scraping API to Agent Web-Data Benchmark v2

Hi Decodo Partnerships Team,

I just published v1 of **Agent Web-Data Benchmark**, comparing URL-to-Markdown APIs across 35 unique domains (Firecrawl, Exa, Jina, Tavily, ScraperAPI): https://robert-nasyrov.github.io/agent-webdata-bench/

We are expanding to v2 (50+ domains, weekly runs) and want to include **Decodo Web Scraping API** with native Markdown output. Could you share:
1. A small benchmark API trial key / monthly credit pool for our weekly automated checks.
2. Confirmation of your affiliate program signup link (Impact / FirstPromoter) and whether Payoneer or USDT payouts are supported.

Best,
Robert
https://robert-nasyrov.github.io/agent-webdata-bench/ | https://github.com/robert-nasyrov/agent-webdata-bench
