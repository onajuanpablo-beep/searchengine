# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A standalone daily price tracker for a fixed set of PC hardware components. It
scrapes US retailer product pages (no paid APIs), stores price history in
SQLite, and emails a report via Gmail SMTP. Designed to run unattended from
cron.

## Commands

```bash
# Setup (always work inside the venv)
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium   # required for the browser fallback

# Scrape and print the report WITHOUT sending email (primary dev/debug command)
python -m pricetracker --dry-run

# Full run: scrape, store history, send email
python -m pricetracker

# Use an alternate config
python -m pricetracker --config /path/to/config.yaml

# Install the daily cron job (HOUR is 0-23 local, default 8)
scripts/install_cron.sh 8
```

There is no test suite or linter configured. Validate scraper changes by
exercising `pricetracker.scraper.extract_price(html, url)` against sample HTML,
since that function — not the network — holds the parsing logic.

## Architecture

Single Python package `pricetracker/`, orchestrated by `run.py`. Data flows in
one direction: **config → scrape → store → summarize → render → email.**

- `config.py` — loads `config.yaml` (products + per-retailer source URLs +
  scrape settings) and reads email/SMTP secrets from `.env`. Everything is
  parsed into dataclasses (`Config`, `Product`, `Source`, `Settings`,
  `EmailConfig`). This is the single source of truth for *what* to track and
  *where* to send.
- `scraper.py` — fetches a URL and extracts a price. Extraction is **tiered and
  order-dependent**: JSON-LD `Offer`/`AggregateOffer` first (most robust),
  then Open Graph / `itemprop` price meta tags, then per-domain CSS selectors in
  `SITE_SELECTORS` as a last resort. Returns a `PriceResult` that always
  carries either a `price` or an `error` string — failures never raise out of
  `scrape_source`, they become recorded error rows. `scrape_source_browser`
  runs the *same* `extract_price` on browser-rendered HTML.
- `browser.py` — optional headless-Chromium (Playwright) layer used only as a
  fallback. `run.py` calls it for any source whose plain-HTTP scrape returned no
  price. The browser is launched lazily (first failure only) and reused for the
  whole run via `_LazyBrowser`; if Playwright/Chromium isn't installed it logs
  and silently degrades to HTTP-only. `WAIT_SELECTORS` in `scraper.py` tells it
  which element to wait for so JS-populated prices are present before reading.
- `storage.py` — SQLite (`data/prices.db`). Every scrape attempt is appended to
  the `prices` table (including errors). History queries
  (`previous_lowest`, `all_time_low_before`) deliberately use `run_date < today`
  so the current run's rows don't contaminate "vs. yesterday" / "new low"
  comparisons.
- `report.py` — pure rendering. `ProductSummary` computes derived flags
  (`is_new_low`, `below_target`, `delta`) and the module renders both an HTML
  and a plain-text body plus the subject line. No I/O here.
- `email_send.py` — Gmail SMTP (STARTTLS on `smtp.gmail.com:587`) using an app
  password. Sends a multipart text+HTML message.
- `run.py` — the orchestrator and CLI entry (`python -m pricetracker`). Loops
  products → sources, sleeps `request_delay` between requests, records each
  result, builds summaries, then either prints (`--dry-run`) or emails.

## Conventions and gotchas

- **Never commit `.env` or `data/`** — both are gitignored. `.env` holds the
  Gmail app password; `data/prices.db` is local history.
- When adding a retailer that lacks JSON-LD/OG price data, add its domain key
  and CSS selectors to `SITE_SELECTORS` in `scraper.py` rather than special-
  casing logic elsewhere.
- Bot-blocking is expected: Amazon, B&H, and Best Buy frequently return HTTP 403.
  The design tolerates this (error rows), so prefer multiple sources per product
  and lean on scrape-friendly stores. Do not add aggressive evasion.
- `quantity > 1` on a product (e.g. the WD Black ×2) only affects the displayed
  total in the report; the tracked/compared price is always the per-unit lowest.
- `target_price: null` means "no alert"; a number triggers the below-target flag.
- For cron, the script must run from the project dir with the venv's Python so
  `data/` paths and dependencies resolve — `install_cron.sh` handles both.
