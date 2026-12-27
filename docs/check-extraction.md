# Check the text your application reads

An API can return HTTP 200 and put the title you need only in metadata.
This offline command checks the exact field your application consumes.
It uses Python 3.10+ and the standard library. You can copy
[check_extraction.py](../check_extraction.py) by itself. It reads UTF-8 input
and makes no network requests.

For a quick comparison, [check two texts in the free browser demo](https://robert-nasyrov.github.io/agent-webdata-bench/?utm_source=github&utm_medium=referral&utm_campaign=first100#demo).
It checks one phrase locally, ignoring case and collapsing whitespace. Leave out credentials and private data.

## Try a passing and a failing check

Run these commands from the repository root with the
[example response](../examples/extraction.json).

```sh
python check_extraction.py check examples/extraction.json --field data.markdown --require "Example Domain" --require "Learn more"
```

Both phrases occur in the Markdown. The next command looks for a title
that appears only in the metadata.

```sh
python check_extraction.py check examples/extraction.json --field data.markdown --require "Example Domain" --require "A title available only in metadata" --json
```

```json
{"passed": false, "required": 2, "missing": [2]}
```

The second command exits with code 1. Positions start at 1 in the order
of the `--require` flags. The report omits the document and search phrases.
Command arguments may appear in shell history or CI logs. Use public
phrases for your checks.

## Check your own extraction

```sh
python check_extraction.py check page.md --require "Installation" --require "pip install"
python check_extraction.py check - --field results.0.text --require "Installation" --json < response.json
```

The second example uses standard input in a POSIX shell. On PowerShell,
replace `-` with `response.json` and omit the redirection.

- Use plain text or Markdown for a whole-document check. For JSON, supply
  `--field` to select a single string. Separate keys with dots and index
  arrays from zero. Keys containing dots are unsupported.
- Each phrase must occur as a contiguous substring. Matching ignores case,
  applies Unicode NFKC normalization and collapses whitespace. A phrase
  split across lines can match. Markdown punctuation remains significant.
- Choose specific phrases from separate parts of the expected body. A
  matching navigation label can give a false positive. Review failures for
  formatting changes. A pass cannot establish completeness or accuracy.

| Exit | Meaning |
| --- | --- |
| 0 | All phrases matched, or an audit completed |
| 1 | At least one required phrase was missing |
| 2 | Invalid arguments, unreadable input, an invalid field or malformed data |

With `--json`, input errors produce an `error` field. Command syntax errors
use the standard Python argument parser and go to stderr.

## Compare Firecrawl and Tavily on the same pages

Run the free `check` command once per saved text using the same phrases for both APIs.
For each page where the first API fails, see whether the second passes. Count those
matches to estimate how many pages a fallback could recover.

To automate that comparison, our
[offline checker on Gumroad](https://nasyrov1.gumroad.com/l/firecrawl-vs-tavily?utm_source=github&utm_medium=referral&utm_campaign=extraction-kit&utm_content=check-extraction)
**($9 once)** checks both fallback orders and compares cost per usable page at your rates.
Fill the included JSON template with up to 10 pairs of saved outputs per run.
It runs locally with Python 3.9+ and makes no API calls.

## Reproduce the benchmark counts

```sh
python check_extraction.py audit site/data/attempts.csv
python check_extraction.py audit site/data/attempts.csv --provider firecrawl --json
```

The [published CSV](../site/data/attempts.csv) contains 455 attempts,
including repeated calls. Of 446 API responses with HTTP 200, 311 passed
and 135 failed the original benchmark. The 135 comprise 2 detected challenges,
43 recorded errors and 90 missing-phrase cases.

The audit counts recorded labels. The CSV contains no original response
bodies. Each row counts once, including retries. The required columns are
`provider`, `http_status`, `success`, `blocked` and `error`. Only rows with
status 200 enter the pass and failure counts. For a failed row, a true
`blocked` flag takes precedence over a nonempty `error`. The remaining
failures use the benchmark's missing-phrase category. Other datasets
may use different failure labels.

[Explore the results by site and round](https://robert-nasyrov.github.io/agent-webdata-bench/http-200-extraction-failures/?utm_source=github&utm_medium=referral&utm_campaign=first100#explorer).
The benchmark site includes affiliate links for Firecrawl and ScraperAPI.
