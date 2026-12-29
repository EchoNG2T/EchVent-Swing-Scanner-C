"""Nightly scan: screen -> download -> verify -> analyse -> publish JSON for the site.

Usage: python scanner/run.py [--force] [--out site/data]
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import analysis  # noqa: E402
import jlaw  # noqa: E402
import track  # noqa: E402

log = logging.getLogger("scanner")
HERE = os.path.dirname(os.path.abspath(__file__))
HIST_BARS = 90   # sessions kept in archived daily snapshots (latest.json keeps 252)
HIST_WEEKS = 26


def sessions_after(d, count):
    """The next `count` NYSE sessions after date d (ISO string)."""
    start = date.fromisoformat(d) + timedelta(days=1)
    try:
        import pandas_market_calendars as mcal
        sched = mcal.get_calendar("NYSE").schedule(start_date=start, end_date=start + timedelta(days=count * 2 + 10))
        return [x.strftime("%Y-%m-%d") for x in sched.index[:count]]
    except Exception:  # noqa: BLE001
        out, x = [], start
        while len(out) < count:
            if x.weekday() < 5:
                out.append(x.isoformat())
            x += timedelta(days=1)
        return out


def load_json(path, default):
    try:
        with open(path) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(obj, fh, separators=(",", ":"))


CHECK_KEYS = ("ok", "partial", "mismatch", "unverified")


def recheck(out, cfg, ds):
    """Morning pass: re-run the price cross-check for the latest published session, now that
    Nasdaq's history includes it. Only the check fields change; scores and plans are untouched."""
    path = os.path.join(out, "latest.json")
    snap = load_json(path, None)
    if not snap:
        log.info("nothing published yet")
        return 0
    n, lim = cfg["verify"]["sessions_compared"], cfg["verify"]["max_close_diff_pct"]
    dates = snap["dates"]
    todo = [s for s in snap["market"] + snap["items"] if (s.get("check") or {}).get("status") != "ok"]
    log.info("re-checking %d of %d symbols for %s", len(todo), len(snap["items"]) + len(snap["market"]), snap["asOf"])

    def one(s):
        bars = s["bars"]
        d = dates[-len(bars):]
        new = ds.verify(s["t"], d, bars, n, lim)
        if new["status"] != "unverified" or (s.get("check") or {}).get("status") == "unverified":
            new["rechecked"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            s["check"] = new

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(one, todo))
    checks = [s["check"]["status"] for s in snap["items"]]
    snap["checks"] = {k: checks.count(k) for k in CHECK_KEYS}
    snap["rechecked"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    log.info("checks now %s", snap["checks"])
    dump(path, snap)
    day_path = os.path.join(out, "days", snap["asOf"] + ".json")
    day = load_json(day_path, None)
    if day:
        by_t = {s["t"]: s["check"] for s in snap["market"] + snap["items"]}
        for s in day["market"] + day["items"]:
            if s["t"] in by_t:
                s["check"] = by_t[s["t"]]
        day["checks"], day["rechecked"] = snap["checks"], snap["rechecked"]
        dump(day_path, day)
    return 0


def trim_snapshot(snap, keep=HIST_BARS):
    """Smaller copy for the archive: last `keep` sessions, indices shifted to match."""
    n = len(snap["dates"])
    cut = max(0, n - keep)
    out = dict(snap, dates=snap["dates"][cut:])

    def trim(s):
        s = dict(s, bars=s["bars"][cut:], weekly=s["weekly"][-HIST_WEEKS:])
        s["trend"] = [[i - cut, p] for i, p in s["trend"]]
        s["lines"] = [[[i - cut, p] for i, p in ln] for ln in s["lines"]]
        s["sup"] = [dict(z, idx=z["idx"] - cut) for z in s["sup"]]
        s["res"] = [dict(z, idx=z["idx"] - cut) for z in s["res"]]
        if s.get("jlaw"):
            g = dict(s["jlaw"]["geo"])
            if g.get("tl"):
                g["tl"] = [[i - cut, p] for i, p in g["tl"]]
            if g.get("base"):
                g["base"] = [g["base"][0] - cut] + g["base"][1:]
            s["jlaw"] = dict(s["jlaw"], geo=g)
        return s
    out["items"] = [trim(s) for s in snap["items"]]
    out["market"] = [trim(s) for s in snap["market"]]
    out["archived"] = True
    return out


def update_track(out_dir, snap, bars_by_t, cfg, ds):
    path = os.path.join(out_dir, "track.json")
    data = load_json(path, {"records": []})
    start = cfg["track"].get("start_date", "")
    recs = [r for r in data["records"] if r["date"] >= start]  # earlier signals are excluded on purpose
    have = {(r["date"], r["t"], r["side"], r.get("mode", "EV")) for r in recs}
    for s in snap["items"]:
        cands = [("EV", k, s["side"][k]["plan"], s["side"][k]["score"], s["nameP"]) for k in ("L", "S")]
        if s.get("jlaw"):
            j = s["jlaw"]
            cands.append(("JL", j["side"], j["plan"], j["score"], j.get("setup")))
        for mode, k, p, score, patt in cands:
            if p and snap["asOf"] >= start and (snap["asOf"], s["t"], k, mode) not in have:
                recs.append({"date": snap["asOf"], "t": s["t"], "side": k, "mode": mode, "score": score,
                             "pattern": patt, **{x: p[x] for x in ("entry", "stop", "tp1", "tp2", "rr1", "rr2")},
                             "outcome": "Pending"})
    if data.get("scoring", 1) < track.SCORING:  # exit rule changed: rescore every triggered plan
        for r in recs:
            if r.get("outcome") not in ("Gap skipped", "Not triggered", "Pending"):
                r["outcome"] = "Pending"
    pending = [r for r in recs if r.get("outcome") not in track.FINAL]
    need = sorted({r["t"] for r in pending if r["t"] not in bars_by_t})
    if need:
        bars_by_t.update(ds.download_bars(need, period="6mo"))
    for r in pending:
        if r["t"] in bars_by_t:
            dates, bars = bars_by_t[r["t"]]
            r.update(track.evaluate(r, dates, bars, cfg["track"]["max_hold_sessions"]))
    recs.sort(key=lambda r: (r["date"], r["t"]), reverse=True)
    data = {"updated": snap["asOf"], "scoring": track.SCORING, "summary": track.summary(recs),
            "byMode": {m: track.summary([r for r in recs if r.get("mode", "EV") == m]) for m in ("EV", "JL")},
            "records": recs}
    dump(path, data)
    return data["summary"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "..", "site", "data"))
    ap.add_argument("--force", action="store_true", help="rebuild even if this session is already published")
    ap.add_argument("--recheck", action="store_true", help="only re-run price cross-checks of the latest session")
    ap.add_argument("--limit", type=int, default=0, help="debug: only analyse the first N screened symbols")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    import data_sources as ds

    cfg = load_json(os.path.join(HERE, "config.json"), {})
    f, rules, out = cfg["filter"], cfg["rules"], os.path.abspath(args.out)
    if args.recheck:
        return recheck(out, cfg, ds)

    # 1. benchmarks decide the session date
    bench = ds.download_bars(cfg["benchmarks"], period="2y")
    if any(b not in bench for b in cfg["benchmarks"]):
        log.error("missing benchmark data; aborting")
        return 1
    spy_dates, spy_bars = bench["SPY"]
    as_of = spy_dates[-1]
    ny_now = datetime.now(ZoneInfo("America/New_York"))
    if as_of == ny_now.date().isoformat() and (ny_now.hour, ny_now.minute) < (17, 0):  # wait 1h after the close so Yahoo's daily bar is final
        log.info("less than 1h after the close for %s; latest completed session is the prior one", as_of)
        spy_dates, spy_bars = spy_dates[:-1], spy_bars[:-1]
        as_of = spy_dates[-1]
    published = load_json(os.path.join(out, "index.json"), {}).get("latest", "")
    if published and as_of < published:
        # Yahoo sometimes serves a stale series for a while; never replace a newer published day with an older one
        log.error("data source returned %s but %s is already published; aborting", as_of, published)
        return 1
    if os.path.exists(os.path.join(out, "days", as_of + ".json")) and not args.force:
        log.info("%s already published; nothing to do", as_of)
        return 0
    spy_closes = [b[3] for b in spy_bars]
    cut_to = lambda dates, bars: (dates[:dates.index(as_of) + 1], bars[:dates.index(as_of) + 1]) \
        if as_of in dates else (None, None)  # noqa: E731

    # 2. universe
    uni_path = os.path.join(out, "universe.json")
    try:
        universe = ds.screen_universe(f)
        dump(uni_path, {"asOf": as_of, "symbols": universe})
    except Exception as e:  # noqa: BLE001
        log.warning("screener failed (%s); using cached universe", e)
        universe = load_json(uni_path, {"symbols": []})["symbols"]
    if args.limit:
        universe = universe[:args.limit]
    meta = {u["t"]: u for u in universe}

    # 3. bars + TradingView-style filter
    bars_by_t = ds.download_bars([u["t"] for u in universe], period="2y")
    passed = []
    for t, (dates, bars) in bars_by_t.items():
        dates, bars = cut_to(dates, bars)
        if not dates or len(bars) < analysis.WINDOW + 10 or dates[-1] != as_of:
            continue
        bars_by_t[t] = (dates, bars)
        ok, bt, turnover = analysis.passes_filter(dates, bars, spy_dates, spy_closes, meta[t].get("mcap"), f)
        if ok:
            meta[t]["beta"] = round(bt, 2)
            meta[t]["turnover"] = turnover
            passed.append(t)
    log.info("%d symbols pass the %s filter", len(passed), cfg["screen_name"])

    # 4. profile, earnings and cross-checks for the finalists
    window = sessions_after(as_of, rules["earnings_window_sessions"])
    next_session = window[0]
    earn_lo, earn_hi = as_of, window[-1]

    def enrich(t):
        m = meta[t]
        pr = ds.profile(t)
        for k in ("sector", "name"):
            if pr.get(k):
                m[k] = pr[k]
        hits = [d[:10] for d in pr.get("earnings", []) if earn_lo <= d[:10] <= earn_hi]
        m["earnDate"] = hits[0] if hits else None
        m["nextEarnings"] = (pr.get("earnings") or [None])[0]
        dates, bars = bars_by_t[t]
        m["check"] = ds.verify(t, dates, bars, cfg["verify"]["sessions_compared"], cfg["verify"]["max_close_diff_pct"])
        m["sources"] = ds.source_links(t, m.get("ex", ""))
        return t

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(enrich, passed))

    # 5. market regime
    market = []
    for b in cfg["benchmarks"]:
        dates, bars = cut_to(*bench[b])
        bm = {"name": b, "ex": "NYSE Arca" if b == "SPY" else "NASDAQ", "sources": ds.source_links(b, "")}
        bm["check"] = ds.verify(b, dates, bars, cfg["verify"]["sessions_compared"], cfg["verify"]["max_close_diff_pct"])
        market.append(analysis.analyse(b, dates, bars, spy_closes, None, rules, bm))
    regime = {"spy": market[0]["d"], "qqq": market[1]["d"] if len(market) > 1 else 0}
    regime["label"] = ("Risk-on" if regime["spy"] == regime["qqq"] == 1 else
                       "Risk-off" if regime["spy"] == regime["qqq"] == -1 else "Mixed")

    # 6. analyse
    items = []
    for t in passed:
        dates, bars = bars_by_t[t]
        try:
            it = analysis.analyse(t, dates, bars, spy_closes, market, rules, meta[t])
            it["jlaw"] = jlaw.analyse(it, dates, bars, spy_closes, market, rules)
            items.append(it)
        except Exception as e:  # noqa: BLE001
            log.warning("analysis failed for %s: %s", t, e)
    items.sort(key=lambda s: (-(s["side"][s["pick"]]["plan"] is not None), -s["pickscore"], s["t"]))

    checks = [s["check"]["status"] for s in items]
    snap = {
        "version": cfg["version"], "asOf": as_of, "next": next_session,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "screen": {"name": cfg["screen_name"], "screened": len(universe), "passed": len(items), "filter": f},
        "rules": rules, "regime": regime,
        "checks": {k: checks.count(k) for k in CHECK_KEYS},
        "dates": spy_dates[-analysis.WINDOW:], "market": market, "items": items,
    }

    # 7. track record, then publish
    snap["track"] = update_track(out, snap, bars_by_t, cfg, ds)
    dump(os.path.join(out, "latest.json"), snap)
    dump(os.path.join(out, "days", as_of + ".json"), trim_snapshot(snap))
    idx = load_json(os.path.join(out, "index.json"), {"days": []})
    days = [d for d in idx["days"] if d["date"] != as_of]
    plans = [s for s in items if s["side"][s["pick"]]["plan"]]
    jplans = [s for s in items if s["jlaw"]["plan"]]
    days.append({"date": as_of, "n": len(items), "plans": len(plans), "jplans": len(jplans),
                 "top": [s["t"] for s in plans[:3]] or [s["t"] for s in items[:3]], "regime": regime["label"]})
    days.sort(key=lambda d: d["date"], reverse=True)
    dump(os.path.join(out, "index.json"), {"latest": days[0]["date"], "days": days})
    log.info("published %s: %d symbols, %d conditional plans, %d Multi-Edge plans", as_of, len(items), len(plans), len(jplans))
    return 0


if __name__ == "__main__":
    sys.exit(main())
