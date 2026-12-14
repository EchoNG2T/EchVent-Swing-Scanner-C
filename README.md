# EchVent Swing Scanner

A daily end-of-day swing-trade scanner for US stocks, published free on GitHub Pages.

**Live site:** https://echong2t.github.io/EchVent-Swing-Scanner-C/

Every weekday after the close, a GitHub Actions job:

1. **Screens** US stocks with the same rules as the TradingView *Main Stage* screen
   (price above SMA 200, market cap > $2B, 1-year beta > 1, 1-month price × volume > $900M).
   TradingView has no screener API, so the rules live in [`scanner/config.json`](scanner/config.json). Edit them there.
2. **Downloads** two years of daily candles from Yahoo Finance and **cross-checks** the last 20 closes against
   Nasdaq's published history (Stooq as fallback; Stooq blocks most cloud runners). Any close more than 0.5% apart flags the symbol and blocks a plan.
3. **Analyses** each stock: pivot-based support/resistance zones, daily and weekly trend, 50-day trend line,
   patterns (breakouts, double tops/bottoms, wedges, pullbacks, channels, ranges) and a 100-point long and short score.
4. **Builds conditional plans** with entry trigger, stop loss, TP1 and TP2, then sanity-checks that the levels are in order.
5. **Flags** earnings inside the holding window, moves over 15% in five sessions, and trades against the SPY/QQQ regime.
6. **Scores past plans** (track record) and keeps every day's snapshot so you can browse history.
7. Commits the JSON into `site/data/` and redeploys the site.

The site adds position sizing (account size and risk %, saved in your browser), CSV export and a full ranking table.

## Layout

| Path | What it is |
|---|---|
| `scanner/run.py` | Nightly pipeline: screen → download → verify → analyse → publish |
| `scanner/analysis.py` | Indicators, pivots, patterns, scoring and plan rules (pure Python, testable offline) |
| `scanner/data_sources.py` | Yahoo Finance, Stooq and Nasdaq access |
| `scanner/track.py` | Track record rules |
| `scanner/config.json` | Screen filter and trade rules |
| `site/` | The static website (`index.html`, `app.js`, `app.css`) and `data/` |
| `.github/workflows/scan.yml` | Schedule (weekdays 21:30 and 23:00 UTC) and Pages deploy |

## Run it by hand

- **On GitHub:** Actions → *Daily scan* → *Run workflow* (tick *force* to rebuild the latest session).
- **Locally:** `pip install -r requirements.txt && python scanner/run.py --force`, then
  `python -m http.server -d site` and open http://localhost:8000.

## Disclaimer

Not financial advice. This is an automated, rule-based screen for education and research. It places no orders,
uses free data that can be wrong or late, and its scores are not probabilities. Check prices, news, spreads and
borrow before trading.
