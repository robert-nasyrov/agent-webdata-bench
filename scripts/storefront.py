"""Links registered in Gumroad Analytics for the benchmark author's download."""
from html import escape
from urllib.parse import urlencode


PRODUCT = "https://nasyrov1.gumroad.com/l/firecrawl-vs-tavily"
COPY = {
    "home": (
        "Compare up to 10 pages at once",
        "Check multiple phrases per page, model both fallback orders and enter your costs "
        "to see what each usable page cost. Save the report as Markdown or JSON.",
    ),
    "firecrawl-vs-tavily": (
        "Try both fallback orders on your pages",
        "Give the checker saved Firecrawl and Tavily text and the phrases you need. "
        "See which gaps each API could fill and compare costs using your own bills.",
    ),
    "firecrawl-alternatives": (
        "Could Tavily replace Firecrawl for your project?",
        "Pair the same pages from both APIs. See exactly which phrases you would lose "
        "or gain by switching, then check whether either service meets your coverage target.",
    ),
    "best-web-scraping-api-for-ai-agents": (
        "Check what your agent would actually read",
        "Pick a required phrase for each page, such as an installation command. "
        "Compare saved Firecrawl and Tavily outputs and see which pages still need a fallback.",
    ),
    "cheapest-web-scraping-api": (
        "Which API costs less at your coverage target?",
        "Enter your Firecrawl and Tavily costs alongside saved outputs. Compare cost per "
        "usable page and see which service meets your target at the lowest total cost.",
    ),
    "http-200-extraction-failures": (
        "Would the other API find the missing text?",
        "Check the phrases your application relies on in saved Firecrawl and Tavily results. "
        "See which phrases went missing and which pages failed on both services.",
    ),
    "scraping-api-repeatability": (
        "Would switching APIs help after a miss?",
        "Use matched Firecrawl and Tavily outputs to estimate how many misses each service "
        "could recover as a fallback. The checker runs locally without making new requests.",
    ),
}


def render_checker(path: str) -> str:
    slug = path.rstrip("/") or "home"
    if slug not in COPY:
        return ""
    title, body = COPY[slug]
    demo = ('<p><a href="../#demo">Try the free one-page demo</a> before comparing a batch.</p>'
            if slug not in {"home", "firecrawl-vs-tavily", "http-200-extraction-failures"} else "")
    query = urlencode({
        "utm_source": "benchmark" if slug == "home" else "benchmark-guides",
        "utm_medium": "referral",
        "utm_campaign": "extraction-kit",
        "utm_content": slug,
    })
    return f"""{demo}<aside id="offline-checker" aria-labelledby="checker-heading">
  <div>
    <span class="kit-label">Our offline tool · Firecrawl vs Tavily</span>
    <h2 id="checker-heading">{escape(title)}</h2>
    <p>{escape(body)}</p>
    <p class="kit-spec">Python 3.9+ · JSON input · Up to 10 page pairs per run · No API keys</p>
  </div>
  <div class="kit-action">
    <a data-product="offline-extraction-kit" href="{PRODUCT}?{escape(query)}"
       target="_blank" rel="noopener">View on Gumroad <span aria-hidden="true">↗</span></a>
    <strong>$9 once</strong>
  </div>
</aside>"""
