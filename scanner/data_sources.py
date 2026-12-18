"""Network access: Yahoo Finance (universe, bars, profile, earnings) plus Stooq / Nasdaq cross-checks."""
from __future__ import annotations

import csv
import io
import logging
import math
import re
import time
from datetime import date, datetime, timedelta

import pandas as pd
import requests
import yfinance as yf
import tempfile

yf.set_tz_cache_location(tempfile.mkdtemp(prefix="yfcache"))

log = logging.getLogger("scanner")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36", "Accept": "application/json, text/plain, */*"}

EXCHANGES = {"NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ", "NYQ": "NYSE", "ASE": "AMEX", "PCX": "NYSE Arca",
             "BTS": "CBOE"}


# Tickers end up in the public site's HTML, so only plain symbols are accepted.
TICKER_RE = re.compile(r"[A-Z0-9][A-Z0-9.\-^]{0,11}")


# ---------------------------------------------------------------- universe
def screen_universe(f):
    """US common stocks above the market cap floor, from Yahoo's screener (paged, 250 a page)."""
    q = yf.EquityQuery("and", [
        yf.EquityQuery("eq", ["region", "us"]),
        yf.EquityQuery("is-in", ["exchange"] + f["markets"]),
        yf.EquityQuery("gt", ["intradaymarketcap", f["min_market_cap"]]),
        yf.EquityQuery("gt", ["intradayprice", f["prefilter_min_price"]]),
        yf.EquityQuery("gt", ["avgdailyvol3m", f["prefilter_min_avg_volume"]]),
    ])
    out, offset = {}, 0
    while True:
        for attempt in range(3):
            try:
                r = yf.screen(q, offset=offset, size=250, sortField="intradaymarketcap", sortAsc=False)
                break
            except Exception as e:  # noqa: BLE001
                log.warning("screen page %s failed (%s), retrying", offset, e)
                time.sleep(3 * (attempt + 1))
        else:
            raise RuntimeError("Yahoo screener unavailable")
        quotes = r.get("quotes", [])
        for x in quotes:
            t = x.get("symbol")
            if not t or not TICKER_RE.fullmatch(t) or x.get("quoteType") not in (None, "EQUITY"):
                continue
            out[t] = {"t": t, "name": x.get("longName") or x.get("shortName") or t,
                      "ex": EXCHANGES.get(x.get("exchange"), x.get("fullExchangeName", "")),
                      "mcap": x.get("marketCap")}
        offset += len(quotes)
        total = r.get("total", 0)
        if not quotes or offset >= total:
            break
    log.info("screener returned %d symbols", len(out))
    return list(out.values())


# ---------------------------------------------------------------- bars
def _frame_to_bars(df):
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    df = df[df["Volume"].fillna(0) >= 0]
    dates = [d.strftime("%Y-%m-%d") for d in df.index]
    bars = [[float(o), float(h), float(l), float(c), float(v if not math.isnan(v) else 0)]
            for o, h, l, c, v in zip(df["Open"], df["High"], df["Low"], df["Close"], df["Volume"])]
    return dates, bars


def download_bars(tickers, period="2y", chunk=150, retry=True):
    """Daily split-adjusted (not dividend-adjusted) OHLCV from Yahoo, as {ticker: (dates, bars)}."""
    out = {}
    tickers = list(dict.fromkeys(tickers))
    for i in range(0, len(tickers), chunk):
        part = tickers[i:i + chunk]
        for attempt in range(3):
            try:
                df = yf.download(part, period=period, interval="1d", auto_adjust=False, actions=False,
                                 group_by="ticker", threads=True, progress=False, multi_level_index=True)
                break
            except Exception as e:  # noqa: BLE001
                log.warning("download chunk %d failed (%s)", i, e)
                time.sleep(5 * (attempt + 1))
        else:
            continue
        for t in part:
            try:
                sub = df[t] if isinstance(df.columns, pd.MultiIndex) else df
                dates, bars = _frame_to_bars(sub)
                if dates:
                    out[t] = (dates, bars)
            except KeyError:
                pass
        time.sleep(1)
    missing = [t for t in tickers if t not in out]
    if missing and retry:
        # yfinance's threaded downloads sometimes drop a symbol ("database is locked"); retry one by one
        log.info("retrying %d symbols without threads", len(missing))
        for t in missing:
            try:
                df = yf.download(t, period=period, interval="1d", auto_adjust=False, actions=False,
                                 threads=False, progress=False, multi_level_index=False)
                dates, bars = _frame_to_bars(df)
                if dates:
                    out[t] = (dates, bars)
            except Exception as e:  # noqa: BLE001
                log.warning("retry failed for %s: %s", t, e)
    log.info("downloaded bars for %d / %d symbols", len(out), len(tickers))
    return out


# ---------------------------------------------------------------- cross-checks
def _stooq(t, start, end):
    sym = t.lower().replace(".", "-") + ".us"
    url = "https://stooq.com/q/d/l/?s={}&i=d&d1={}&d2={}".format(sym, start.strftime("%Y%m%d"), end.strftime("%Y%m%d"))
    r = requests.get(url, headers=UA, timeout=10)
    if r.status_code != 200 or not r.text.startswith("Date"):
        return None
    rows = {}
    for row in csv.DictReader(io.StringIO(r.text)):
        try:
            rows[row["Date"]] = float(row["Close"])
        except (KeyError, ValueError):
            pass
    return rows or None


def _nasdaq(t, start, end, tries=2):
    url = ("https://api.nasdaq.com/api/quote/{}/historical?assetclass=stocks&fromdate={}&todate={}&limit=60"
           .format(t.replace("-", "."), start.isoformat(), end.isoformat()))
    for i in range(tries):
        try:
            r = requests.get(url, headers=UA, timeout=15)
            break
        except requests.RequestException:
            if i + 1 == tries:
                raise
            time.sleep(3)
    if r.status_code != 200:
        return None
    rows = (((r.json() or {}).get("data") or {}).get("tradesTable") or {}).get("rows") or []
    out = {}
    for row in rows:
        try:
            d = datetime.strptime(row["date"], "%m/%d/%Y").strftime("%Y-%m-%d")
            out[d] = float(str(row["close"]).replace("$", "").replace(",", ""))
        except (KeyError, ValueError):
            pass
    return out or None


_FAILS = {"Nasdaq": 0, "Stooq": 0}
_MAX_FAILS = 8  # after this many errors in a row a source is treated as down for the rest of the run


def verify(t, dates, bars, n, max_diff_pct):
    """Compare the last n Yahoo closes with Nasdaq, falling back to Stooq (Stooq often blocks cloud runners)."""
    start = date.fromisoformat(dates[-n]) - timedelta(days=3)
    end = date.fromisoformat(dates[-1]) + timedelta(days=1)
    for name, fn in (("Nasdaq", _nasdaq), ("Stooq", _stooq)):
        if _FAILS[name] >= _MAX_FAILS:
            continue
        try:
            other = fn(t, start, end)
            _FAILS[name] = 0
        except Exception as e:  # noqa: BLE001
            _FAILS[name] += 1
            if _FAILS[name] == _MAX_FAILS:
                log.warning("%s is not answering (%s); skipping it for the rest of this run", name, e)
            other = None
        if not other:
            continue
        diffs = []
        for d, b in zip(dates[-n:], bars[-n:]):
            if d in other and other[d] > 0:
                diffs.append((abs(b[3] / other[d] - 1) * 100, d))
        if len(diffs) < max(3, n // 2):
            continue
        worst = max(diffs)
        res = {"status": "ok" if worst[0] <= max_diff_pct else "mismatch", "source": name,
               "compared": len(diffs), "maxDiff": round(worst[0], 3), "worstDate": worst[1]}
        if dates[-1] in other:
            res["otherClose"] = round(other[dates[-1]], 2)
        elif res["status"] == "ok":
            # the source has not published the newest session yet (Nasdaq adds it overnight);
            # older closes match, the newest one is re-checked by the morning run
            res["status"] = "partial"
        return res
    return {"status": "unverified", "source": None, "compared": 0}


# ---------------------------------------------------------------- profile and earnings
def profile(t):
    out = {}
    tk = yf.Ticker(t)
    try:
        info = tk.info or {}
        out["sector"] = info.get("sector") or info.get("industry") or ""
        out["name"] = info.get("longName") or info.get("shortName")
        out["mcap"] = info.get("marketCap")
    except Exception as e:  # noqa: BLE001
        log.debug("info failed for %s: %s", t, e)
    try:
        cal = tk.calendar or {}
        ed = cal.get("Earnings Date") if isinstance(cal, dict) else None
        if ed:
            out["earnings"] = [d.isoformat() if hasattr(d, "isoformat") else str(d) for d in ed]
    except Exception as e:  # noqa: BLE001
        log.debug("calendar failed for %s: %s", t, e)
    return out


def source_links(t, ex):
    slug = t.lower().replace("-", ".")
    exs = {"NASDAQ": "nasdaq", "NYSE": "nyse", "AMEX": "nyseamerican", "NYSE Arca": "nysearca"}.get(ex, "nasdaq")
    return {
        "yf": "https://finance.yahoo.com/quote/{}/history/".format(t),
        "st": "https://stooq.com/q/d/?s={}.us".format(slug.replace(".", "-")),
        "sa": "https://stockanalysis.com/{}/{}/history/".format("etf" if t in ("SPY", "QQQ") else "stocks", slug),
        "ce": "https://chartexchange.com/symbol/{}-{}/historical/".format(exs, slug),
    }
