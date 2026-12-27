# Web scraping API benchmark for AI agents

[Agent Web-Data API Benchmark](https://robert-nasyrov.github.io/agent-webdata-bench/) compares
five URL-to-Markdown APIs across 35 domains. The December 25, 2026 release contains
455 measured attempts. Firecrawl and ScraperAPI links may earn a commission.
All five providers use the same success criteria.

**135 of 446 HTTP 200 responses failed our content check.** In 90 cases the service returned
text without a recorded error or detected challenge, but a required phrase was missing.
Those 90 attempts cover 19 distinct URLs. Phrase matching can miss text after changes in formatting.

[Inspect a site and round](https://robert-nasyrov.github.io/agent-webdata-bench/http-200-extraction-failures/?utm_source=github&utm_medium=referral&utm_campaign=first100#explorer) ·
[Browse all 22 reports](https://robert-nasyrov.github.io/agent-webdata-bench/?utm_source=github&utm_medium=referral&utm_campaign=first100#guides) ·
[Raw CSV](site/data/attempts.csv) · [Reference phrases](registry/urls_v1.yaml)

## Check your own API responses

[Try the free browser demo](https://robert-nasyrov.github.io/agent-webdata-bench/?utm_source=github&utm_medium=referral&utm_campaign=first100#demo).
Paste two saved texts and enter one required phrase. The comparison runs in the browser.
The sample is fictional. A match only tells you that the phrase appears somewhere in the text.

[check_extraction.py](check_extraction.py) checks the exact field your application uses.
It runs locally with Python 3.10+ and the standard library. No API key or installation is required.
From the repository root, try the sample response and audit the benchmark CSV.

```sh
python check_extraction.py check examples/extraction.json --field data.markdown --require "Example Domain" --require "Learn more" --json
python check_extraction.py audit site/data/attempts.csv
```

The first command checks for two phrases. A missing phrase produces exit code 1 and its position
in the list. The second counts the outcomes already recorded in the CSV.
[Try the failing example, standard input and CI output](docs/check-extraction.md).

**Would a second API cover the gaps?** In our [matched comparison](https://robert-nasyrov.github.io/agent-webdata-bench/firecrawl-vs-tavily/#fallback),
Tavily passed 1 of the 14 checks Firecrawl missed. Firecrawl passed 36 of the 49 Tavily missed.
We paired separately recorded calls by URL and round to estimate fallback coverage.

For your own data, the CLI above is free. Our
[Firecrawl vs Tavily offline checker on Gumroad](https://nasyrov1.gumroad.com/l/firecrawl-vs-tavily?utm_source=github&utm_medium=referral&utm_campaign=extraction-kit&utm_content=readme)
**($9 once)** compares up to 10 pairs of saved outputs per run. It models both fallback orders
and calculates cost per usable page from your bills. It runs locally with Python 3.9+ and JSON.

## Choose an API

| Question | Compare on the same inputs |
|---|---|
| Can I replace Firecrawl? | [Firecrawl alternatives](https://robert-nasyrov.github.io/agent-webdata-bench/firecrawl-alternatives/?utm_source=github) |
| Which API suits my agent? | [Latency and token limits](https://robert-nasyrov.github.io/agent-webdata-bench/best-web-scraping-api-for-ai-agents/?utm_source=github) |
| What does a usable result cost? | [Cost per successful extraction](https://robert-nasyrov.github.io/agent-webdata-bench/cheapest-web-scraping-api/?utm_source=github) |
| Would another attempt help? | [Round-to-round changes on 140 service and URL pairs](https://robert-nasyrov.github.io/agent-webdata-bench/scraping-api-repeatability/) |
| How quickly does usable text arrive? | [Latency on the ten shared first-round successes](https://robert-nasyrov.github.io/agent-webdata-bench/scraping-api-latency/) |
| Will it fit the model context? | [Markdown token counts for nine shared references](https://robert-nasyrov.github.io/agent-webdata-bench/markdown-token-overhead/) |
| Does the page type matter? | [Documentation](https://robert-nasyrov.github.io/agent-webdata-bench/documentation-extraction-apis/), [JavaScript apps](https://robert-nasyrov.github.io/agent-webdata-bench/javascript-page-extraction-apis/), [storefronts](https://robert-nasyrov.github.io/agent-webdata-bench/ecommerce-page-extraction-apis/), [forums and catalogs](https://robert-nasyrov.github.io/agent-webdata-bench/forum-catalog-extraction-apis/) and [access challenges](https://robert-nasyrov.github.io/agent-webdata-bench/web-extraction-failure-modes/) |

### Reproduce the HTTP 200 breakdown

Run this from the repository root. It reads the published CSV locally and makes no network calls.

```python
import csv
from collections import Counter

with open("site/data/attempts.csv", encoding="utf-8-sig", newline="") as source:
    rows = [r for r in csv.DictReader(source) if r["http_status"] == "200"]
misses = [r for r in rows if r["success"] == "False"]
counts = Counter("challenge" if r["blocked"] == "True" else
                 "error" if r["error"] else "missing phrase" for r in misses)
print(len(rows), len(misses), counts)
```

Expected output is 446 responses, 135 failed checks, 2 challenges, 43 recorded errors and 90 missing-phrase cases.
ScraperAPI completed one round. The other four services each completed three. Counts include repeated calls.

### Cost and matched comparisons

Compare Firecrawl with [Jina Reader](https://robert-nasyrov.github.io/agent-webdata-bench/firecrawl-vs-jina/),
[Exa](https://robert-nasyrov.github.io/agent-webdata-bench/firecrawl-vs-exa/),
[ScraperAPI](https://robert-nasyrov.github.io/agent-webdata-bench/firecrawl-vs-scraperapi/) or
[Tavily](https://robert-nasyrov.github.io/agent-webdata-bench/firecrawl-vs-tavily/).
The [cost calculator](https://robert-nasyrov.github.io/agent-webdata-bench/#cw-heading)
includes billed Firecrawl responses that missed required text. The raw v1 export preserves the original nominal estimate.

### Rebuild from the public data

Use Python 3.12 with the dependencies from `requirements.txt`. No API keys are needed.

```sh
python -B scripts/build_site.py --from-public
python -B -m unittest discover -s tests
node --test tests/measure.test.cjs tests/metrica.test.cjs tests/demo.test.cjs
python -B scripts/weekly_check.py
```

### Optional analytics

On the official project site, Yandex Metrica loads after a visitor opts in. Choose **Analytics settings**
at the bottom of any page to change that choice. Session Replay, form analysis and click maps are off.
Events distinguish a provider visit attempt, its affiliate subset, a dataset download click,
an accepted signup and a click to our Gumroad product. The `gumroad_click` event records
interest only. Sales are reported separately in Gumroad. The signup event carries no email address. Installation checks with
`?awb_check=1` are marked `traffic=installation_check` and cannot trigger these goals.
The site works when analytics is declined or blocked.

### Release monitoring

[Weekly checks](https://github.com/robert-nasyrov/agent-webdata-bench/actions/workflows/weekly.yml)
run on Mondays at 03:17 UTC. The job checks the release, compares deployed files and
samples up to seven public documentation pages using anonymous Jina Reader requests.
See the run summary and weekly-report artifact for results. Full provider reruns need
separate quotas. The check never overwrites the five-provider comparison.

## Что проверяем

Гипотеза H1: разработчики ИИ-агентов будут выбирать web-data API по независимому
живому бенчмарку, а бенчмарк будет получать партнёрские клики и спонсоров.

Пилот отвечает на один вопрос: **какие API отдают чистый и свежий контент
по URL, сколько это стоит и как быстро**. Не "какой скрапер лучше вообще",
а конкретный срез: URL -> извлечённый текст -> якорные фразы -> токены -> цена.

## Выпуск v1 (2026-12-25)

Публичная версия v1 прогнана в режиме `round-robin` на **35 уникальных доменах** (5 категорий × 7 URL) с чистыми эталонами (`baselines/`, 15/35 страниц с `recall = 1.0`).

- Чистый сводный датасет: `results/v1-2026-12-25-clean/` (`455` попыток: 4 провайдера × 105 + `scraperapi` круг 1 × 35 до исчерпания бесплатного триала во 2-м круге).
- Статический сайт и выгрузки: `site/index.html`, `site/llms.txt`, `site/robots.txt`, `site/data/summary.json`, `site/data/attempts.csv`.
- Черновики постов и писем вендорам: `outreach/LAUNCH_PACK.md`.

```powershell
python scripts/verify_urls.py --urls registry/urls_v1.yaml
python scripts/build_baselines.py --urls registry/urls_v1.yaml
python scripts/build_site.py --run results/v1-2026-12-25-clean --urls registry/urls_v1.yaml --out site
```

## Что внутри

| Путь | Что это |
|---|---|
| `registry/providers.yaml` | реестр 8 провайдеров: docs/pricing, env keys, партнёрка, даты проверки |
| `registry/urls.yaml` | 15 URL в 5 категориях, якорные фразы, результат preflight |
| `src/awb/adapters.py` | адаптеры API (Firecrawl, Jina, Tavily, Exa, Oxylabs, ScraperAPI) |
| `src/awb/metrics.py` | content_recall, block markers, token_overhead, judge |
| `src/awb/runner.py` | CLI-раннер: попытки, сырые ответы, JSONL, summary |
| `scripts/build_baselines.py` | сборка эталонов из прямого HTTP + manifest |
| `baselines/` | 6 эталонов чистого текста + `manifest.json` (8 CSR/blocked skipped) |
| `results/` | результаты прогонов (в git не попадают) |

## Быстрый старт

```powershell
cd C:\CRMLife\agent-webdata-bench
python -m pip install -r requirements.txt
Copy-Item .env.example .env   # заполнить ключи в .env, в чат их не вставлять
python run_pilot.py --dry-run
python run_pilot.py --providers firecrawl --limit 1 --attempts 1
python run_pilot.py --providers firecrawl,jina,tavily,exa,oxylabs,scraperapi --attempts 3 --out results\pilot-2026-12-25
```

`--dry-run` ничего не вызывает: печатает выбранных провайдеров, URL и чего не
хватает в `.env`. Первый живой запуск — один провайдер и один URL, чтобы
проверить форму ответа API. Формы запросов в адаптерах написаны по
документации и **живьём не проверялись** — при первом запуске их надо сверить
с ответом.

## Калибровка v6 (2026-12-25, Jina Reader, без ключа)

После правок по ревью: 15 URL × 1 попытка → **12/15 success**; 1 block-page
(Indeed, Cloudflare), 2 empty-response (G2, StackOverflow).
p50 3610 мс, p95 18142 мс (считается только по success), median tokens 7019.
Это проверка пайплайна, **не** сравнение провайдеров.
Сырые ответы — в `results/_probe-jina-v6/`.

Что поймано и исправлено до официального прогона:

- **кэш**: Firecrawl `maxAge: 0`, Jina `X-No-Cache: true`. p50 Jina вырос
  с ~0.8 с до ~3.6 с — согласуется с тем, что раньше отдавался кэш;
- **шапка Jina** (`Title:` / `URL Source:`) отрезается до `Markdown Content:`;
  короткие якоря (Zillow, Etsy, IKEA, G2, Walmart) заменены фразами из тела;
- **spa-категория**: react/vue/next оказались SSR → заменены на excalidraw,
  diagrams.net, Telegram Web (якоря есть только в rendered-ответе);
- **Oxylabs** переведён на `webapi.oxylabs.io/v1/scrape` (output markdown,
  run_js=true; ключ `OXYLABS_WEB_API_KEY`);
- **ScraperAPI**: `render=true` + `output_format=markdown`;
- **агрегаты** только по `success == True`; добавлен флаг `truncated`;
  повторный запуск в тот же `--out` запрещён (или `--append`).

## Методика v1

1. **Один класс эндпоинтов.** Только извлечение контента по URL. Все адаптеры
   просят нативный markdown: Firecrawl, Jina, Tavily, Exa, Oxylabs
   (`/v1/scrape`, run_js=true), ScraperAPI (`render=true`, output_format=markdown).
2. **Свежесть.** Firecrawl `maxAge=0`; Jina `X-No-Cache: true`; Exa
   `livecrawl=always`. Для остальных провайдеров явного cache-контроля в запросе
   нет — пишем `unknown`, а не `live`.
3. **Якоря.** Для каждого URL заранее записаны 1–2 длинные фразы из тела
   страницы; служебная шапка Jina в измеряемый текст не входит.
4. **content_recall** = доля найденных якорей. Нормализация: NFKC + lowercase +
   снятие инлайн-markdown + схлопывание пробелов.
5. **blocked** = маркер блокировки в тексте (Just a moment, Cloudflare
   security verification, …). `captcha` больше не является общим маркером.
6. **token_overhead** = `returned_tokens / baseline_tokens`, tiktoken
   `o200k_base`, baseline — `baselines/<url_id>.txt`. Если baseline нет,
   поле = `null`.
7. **truncated** = `token_overhead < 0.5` (флаг; без baseline = null).
8. **success** = HTTP 2xx И нет маркеров блокировки И recall >= 1.0
   (порог задаётся `--min-recall`).
9. **Агрегаты.** `p50_ms_success`, `p95_ms_success`,
   `median_returned_tokens_success`, `median_token_overhead_success` считаются
   **только по success == True**. Ошибки и block-страницы в скорость не попадают.
10. Попытки: 3 на пару провайдер × URL. Храним каждую попытку отдельно
    (`attempts.jsonl`), агрегаты — в `summary.json`.
11. **Повторный запуск** в непустой `--out` запрещён; можно `--append` —
    тогда summary пересобирается из всего `attempts.jsonl`.
12. **Цена.** В `providers.yaml` — `nominal_cost_per_1k_usd` /
    `cost_per_1m_tokens_usd`, `pricing_plan_basis`, `pricing_checked_at`.
    `effective_cost_per_1k_success_usd` = номинал / success_rate, **только если
    неудачные попытки тарифицируются**. Где вендор пишет, что не тарифицируются
    (`billing_on_failed_attempts: false` — Firecrawl, ScraperAPI), берётся
    номинал. Для остальных это верхняя оценка. Для Jina — через
    `median_returned_tokens_success`. Это оценка по номинальному тарифу, не invoice.

## Превью по Jina v6 (read-only пересчёт)

По 6 эталонам: медианный `token_overhead` = 1.954 (0.930 Postgres … 4.058 IKEA sofas),
`truncated` = 0, `effective_cost_per_1k_success_usd` = $0.439 при success_rate 0.8
и медиане 7019 токенов. Wikipedia-эталон не записан: в статье встречается
`captcha challenge`; скрипт сборки эталонов её отклонил (строже, чем judge).

## Партнёрские факты (проверено по первоисточникам)

На 2026-12-25 сверено с affterms (снимок страницы вендора от 2026-10-27):

| Провайдер | Комиссия | Выплата |
|---|---|---|
| ScraperAPI | 50% рекуррент, cap $3 000 на клиента, cookie 60 дней | **PayPal, Payoneer**; ACH/wire от $250 |
| Oxylabs | 50% на клиента, cap $2 000, cookie 30 дней | wire или PayPal, минимум $25 |
| Bright Data | $100 кредитом + 50% revenue share до $2 500 на клиента | способ выплаты в источнике не указан — спрашивать поддержку |

Firecrawl и ScraperAPI подключены на сайте. Ставить проценты и
способы выплат из ответа LLM в реестр запрещено: только строка с URL вендора,
датой проверки и ссылкой на снимок.

## Чего этот пилот не доказывает

- 15 URL — это пилот методики, а не статистически значимый рейтинг.
- Прогон на бесплатных тарифах не равен прогону на платном тарифе.
- Успешный ответ API не означает, что у провайдера хорошая поддержка и SLA.
- Результаты отдельного прогона относятся к выбранным URL и дате замера.

## Циклы H1 (заготовка)

- **Разведчик** — обновляет цены/условия и находит новые API.
- **Бенчмаркер** — `run_pilot.py`, пишет датасет.
- **Издатель** — генерация из открытой выгрузки и публикация через GitHub Pages.
- **Дистрибьютор** — черновики постов/ответов (делает человек).
- **Аналитик** — недельный отчёт и kill/scale (следующий шаг).
