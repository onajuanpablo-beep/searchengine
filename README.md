# PC Parts Price Tracker

[![GitHub](https://img.shields.io/badge/GitHub-onajuanpablo--beep%2Fsearchengine-181717?logo=github)](https://github.com/onajuanpablo-beep/searchengine)

Scrapes US retailer prices for a configured set of PC components once a day and
emails a report to a recipient. No paid APIs — prices are pulled directly from
product pages via structured data (JSON-LD), Open Graph meta tags, and
site-specific selectors.

Tracked by default:

- Minisforum MS-A2
- Crucial 96 GB (2×48 GB) DDR5 kit
- Samsung 990 Pro 1 TB NVMe (or equivalent)
- WD Black SN7100 2 TB NVMe ×2 (or equivalent)

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium   # headless browser for blocked/JS sites
```

On a bare Linux server you may also need the browser's system libraries:

```bash
python -m playwright install-deps chromium   # may require sudo
```

### 1. Configure products

Edit `config.yaml` and replace every `REPLACE_WITH_PRODUCT_URL` with a real US
retailer **product-page** URL (one specific listing per entry). Add more
`sources` for "or equivalent" items — the lowest in-stock price wins.

Set `target_price:` to a number on any product to get a drop alert.

### 2. Configure email

```bash
cp .env.example .env
```

Gmail needs an **App Password** (not your normal password):

1. Enable 2-Step Verification: https://myaccount.google.com/security
2. Create an app password: https://myaccount.google.com/apppasswords
3. Put `GMAIL_USER`, `GMAIL_APP_PASSWORD`, and `EMAIL_TO` in `.env`.

### 3. Test

```bash
python -m pricetracker --dry-run   # scrape + print report, no email sent
python -m pricetracker             # scrape + send the email
```

### 4. Schedule daily

```bash
scripts/install_cron.sh 8          # runs every day at 08:00 local time
```

## Notes

- Each source is tried with a plain HTTP request first. If that returns no price
  (the site blocks bots or renders the price with JavaScript), it falls back to
  a headless Chromium browser. This recovers Newegg, Minisforum, and Micro
  Center. Disable it with `use_browser_fallback: false` in `config.yaml`.
- Some retailers (notably Best Buy) block even the headless browser; those
  sources show an error row. List multiple sources per product for resilience.
- Price history is stored in `data/prices.db` (SQLite), which powers the
  "change vs. yesterday" and "all-time low" figures.
- Be polite: `request_delay` in `config.yaml` spaces out requests.
