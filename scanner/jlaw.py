"""J Law mode: rules taken from J Law's YouTube lessons (swing trading, 7 chart tips,
moving averages, parallel channels and trend lines; M.E.T.S. = Multiple Edge Trading Strategy).

Two setups, longs and the mirror image for shorts:
- Tight-range breakout: a base of >= 3 sessions whose range is <= 5%, in a clear trend.
  Enter only on the break of the base (never inside it, never more than ~4% past it),
  stop under the base, aim for one 5-15% swing and at least 2R.
- A.L.P.H.A. pullback (multiple-edge trading area): at least 3 edges at the same price -
  low-volume pullback, 10/20/50-day average band, prior resistance flipped to support
  (breakout level), up-trend line or broken down-trend line, and a high-volume thrust day
  just before the pullback. The stop goes under the whole support area, not on it.
Exits: sell half into strength at the next resistance (TP1), move the stop on the rest to TP1, sell it at 3R (TP2).
"""
from __future__ import annotations

from datetime import date

from analysis import ema, sma

PARTS = ["Trend template", "Relative strength", "Setup", "Volume", "Market", "Reward room"]
PART_MAX = [25, 20, 20, 10, 5, 20]


def quad_witching(d):
    """Third Friday of Mar/Jun/Sep/Dec: J Law ignores the volume on these days."""
    x = date.fromisoformat(d)
    return x.month in (3, 6, 9, 12) and x.weekday() == 4 and 15 <= x.day <= 21


def _sma_series(values, n):
    out, s = [], 0.0
    for i, v in enumerate(values):
        s += v
        if i >= n:
            s -= values[i - n]
        out.append(s / n if i >= n - 1 else None)
    return out


def _pivots(bars, span=3, lookback=120):
    n = len(bars)
    hi, lo = [], []
    for i in range(max(span, n - lookback), n - span):
        if all(bars[i][1] > bars[j][1] for j in range(i - span, i + span + 1) if j != i):
            hi.append(i)
        if all(bars[i][2] < bars[j][2] for j in range(i - span, i + span + 1) if j != i):
            lo.append(i)
    return hi, lo


def _line_at(i1, p1, i2, p2, x):
    return p1 + (p2 - p1) * (x - i1) / (i2 - i1)


def tight_base(bars, k, max_width, min_len=3, max_len=15):
    """Longest base ending at the last bar with range <= max_width %. Returns (start, hi, lo, width%)."""
    n = len(bars)
    best = None
    for m in range(min_len, max_len + 1):
        seg = bars[n - m:]
        hi, lo = max(b[1] for b in seg), min(b[2] for b in seg)
        w = (hi - lo) / lo * 100
        if w <= max_width:
            best = (n - m, hi, lo, w)
    return best


def analyse(s, dates, bars_full, spy_closes, market, rules):
    """Adds the J Law view of one stock. `s` is the item from analysis.analyse (needs atr, res, sup, rs...)."""
    J = rules.get("jlaw", {})
    closes = [b[3] for b in bars_full]
    n = len(bars_full)
    off = n - len(s["bars"])  # index offset between full history and the chart window
    c, a = closes[-1], s["atr"]
    s10, s20, s50, s200 = (sma(closes, x) for x in (10, 20, 50, 200))
    e20 = ema(closes, 20)[-1]
    s50_ser, s200_ser = _sma_series(closes, 50), _sma_series(closes, 200)
    s50_up = s50_ser[-1] > s50_ser[-21]
    s200_up = s200_ser[-1] > s200_ser[-21]
    vols = [b[4] for d, b in zip(dates[-n:], bars_full) if not quad_witching(d)]
    vol50 = sum(vols[-50:]) / min(50, len(vols)) if vols else 0
    hi52 = max(b[1] for b in bars_full[-252:])
    lo52 = min(b[2] for b in bars_full[-252:])
    ret63 = (c / closes[-64] - 1) * 100
    spy63 = (spy_closes[-1] / spy_closes[-64] - 1) * 100
    rs63 = ret63 - spy63

    def side_view(k):
        parts = [0] * 6
        reasons, edges = [], []
        # 1. trend template (Minervini-style stage 2 as J Law describes it)
        checks = [c > s200, c > s50, s50 > s200, s50_up, s200_up] if k == 1 else \
                 [c < s200, c < s50, s50 < s200, not s50_up, not s200_up]
        parts[0] = 5 * sum(checks)
        if sum(checks) < 4:
            reasons.append("Not a clear " + ("uptrend" if k == 1 else "downtrend") +
                           " (price, 50-day and 200-day averages)")
        # 2. relative strength: 3-month return vs SPY, and distance from the 52-week extreme
        parts[1] = max(0, min(12, round(6 + 0.4 * rs63 * k)))
        dist = (hi52 - c) / hi52 * 100 if k == 1 else (c - lo52) / lo52 * 100
        parts[1] += 8 if dist <= 10 else 5 if dist <= 20 else 2 if dist <= 30 else 0
        # 3. setup: tight base breakout or A.L.P.H.A. pullback, whichever is stronger
        base = tight_base(bars_full, k, J.get("base_max_width_pct", 5))
        base_pts = 0
        if base:
            w = base[3]
            base_pts = 20 if w <= 3 else 16 if w <= 5 else 0
            # the base must sit near the trend's extreme (a flag/shelf), not mid-range
            if k == 1 and base[1] < 0.85 * hi52:
                base_pts = 0
            if k == -1 and base[2] > 1.15 * lo52:
                base_pts = 0
        last = bars_full[-1]
        lo_zone, hi_zone = (last[2], c) if k == 1 else (c, last[1])
        meta_levels = []
        # E1 low-volume pullback (or bounce for shorts)
        pulled = (closes[-1] < max(closes[-4:-1])) if k == 1 else (closes[-1] > min(closes[-4:-1]))
        if pulled and vol50 and last[4] < 0.8 * vol50 and not quad_witching(dates[-1]):
            edges.append("Low-volume " + ("pullback" if k == 1 else "bounce"))
        # E2 moving-average band
        for name, v in (("10-day SMA", s10), ("20-day SMA/EMA", (s20 + e20) / 2), ("50-day SMA", s50)):
            if v and lo_zone - 0.35 * a <= v <= hi_zone + 0.35 * a and (c - v) * k >= -0.3 * a:
                edges.append(name + " " + ("support" if k == 1 else "resistance"))
                meta_levels.append(v)
                break
        # E3 prior resistance flipped to support (breakout level) / support flipped to resistance
        ph, pl = _pivots(bars_full)
        flips = []
        if k == 1:
            for i in ph:
                p = bars_full[i][1]
                if i < n - 6 and max(b[3] for b in bars_full[i + 1:]) > p + 0.2 * a and lo_zone - 0.5 * a <= p <= hi_zone + 0.25 * a:
                    flips.append(p)
        else:
            for i in pl:
                p = bars_full[i][2]
                if i < n - 6 and min(b[3] for b in bars_full[i + 1:]) < p - 0.2 * a and lo_zone - 0.25 * a <= p <= hi_zone + 0.5 * a:
                    flips.append(p)
        if flips:
            edges.append("Breakout level flipped to " + ("support" if k == 1 else "resistance"))
            meta_levels.append(flips[-1])
        # E4 trend line: up-trend line (two rising swing lows) or broken down-trend line
        tl = None
        lows_r = [i for i in pl if i >= n - 90]
        highs_r = [i for i in ph if i >= n - 90]
        if k == 1 and len(lows_r) >= 2 and bars_full[lows_r[-1]][2] > bars_full[lows_r[-2]][2]:
            i1, i2 = lows_r[-2], lows_r[-1]
            v = _line_at(i1, bars_full[i1][2], i2, bars_full[i2][2], n - 1)
            if lo_zone - 0.5 * a <= v <= hi_zone + 0.25 * a:
                edges.append("Up-trend line support")
                meta_levels.append(v)
                tl = [[i1 - off, round(bars_full[i1][2], 2)], [n - 1 - off, round(v, 2)]]
        if k == -1 and len(highs_r) >= 2 and bars_full[highs_r[-1]][1] < bars_full[highs_r[-2]][1]:
            i1, i2 = highs_r[-2], highs_r[-1]
            v = _line_at(i1, bars_full[i1][1], i2, bars_full[i2][1], n - 1)
            if lo_zone - 0.25 * a <= v <= hi_zone + 0.5 * a:
                edges.append("Down-trend line resistance")
                meta_levels.append(v)
                tl = [[i1 - off, round(bars_full[i1][1], 2)], [n - 1 - off, round(v, 2)]]
        if not tl:
            # broken counter-trend line now acting the other way (DTL -> support for longs)
            src = highs_r if k == 1 else lows_r
            col = 1 if k == 1 else 2
            if len(src) >= 2 and (bars_full[src[-1]][col] - bars_full[src[-2]][col]) * k < 0:
                i1, i2 = src[-2], src[-1]
                v = _line_at(i1, bars_full[i1][col], i2, bars_full[i2][col], n - 1)
                broke = (c > v) if k == 1 else (c < v)
                if broke and lo_zone - 0.5 * a <= v <= hi_zone + 0.5 * a:
                    edges.append("Broken " + ("down" if k == 1 else "up") + "-trend line")
                    meta_levels.append(v)
                    tl = [[i1 - off, round(bars_full[i1][col], 2)], [n - 1 - off, round(v, 2)]]
        # E5 a high-volume thrust day in the trade direction within the last 5 sessions
        for j in range(n - 6, n - 1):
            b, pc = bars_full[j], bars_full[j - 1][3]
            if (b[3] / pc - 1) * 100 * k >= 2 and vol50 and b[4] >= 1.4 * vol50 and not quad_witching(dates[-n + j]):
                edges.append("High-volume " + ("thrust" if k == 1 else "drop") + " day before the pullback")
                break
        meta_pts = min(20, 5 * len(edges)) if len(edges) >= 2 else 0
        setup = None
        if base_pts and base_pts >= meta_pts:
            setup = "Tight-range breakout" if k == 1 else "Tight-range breakdown"
            parts[2] = base_pts
        elif len(edges) >= J.get("min_edges", 3):
            setup = "A.L.P.H.A. pullback" if k == 1 else "A.L.P.H.A. bounce short"
            parts[2] = meta_pts
        else:
            parts[2] = max(base_pts // 2, meta_pts // 2)
            reasons.append("No tight base (≤{}%) and fewer than {} edges at one price".format(
                J.get("base_max_width_pct", 5), J.get("min_edges", 3)))
        # 4. volume: dry-up inside the base or on the pullback
        if setup and setup.startswith("Tight") and vol50:
            m = n - base[0]
            bv = sum(b[4] for b in bars_full[-m:]) / m
            parts[3] = 10 if bv < 0.8 * vol50 else 6 if bv < vol50 else 2
        else:
            parts[3] = 10 if any(e.startswith("Low-volume") for e in edges) else 4 if vol50 and last[4] < vol50 else 0
        # 5. market
        parts[4] = round(sum(2.5 if m["d"] == k else 1 if m["d"] == 0 else 0 for m in market))
        # plan
        plan = None
        if setup and setup.startswith("Tight"):
            if k == 1:
                entry, stop = round(base[1] + 0.01, 2), round(base[2] - 0.01, 2)
            else:
                entry, stop = round(base[2] - 0.01, 2), round(base[1] + 0.01, 2)
            max_risk = J.get("max_risk_pct_breakout", 6)
        elif setup:
            levels = meta_levels or [last[2] if k == 1 else last[1]]
            if k == 1:
                entry = round(last[1] + 0.01, 2)
                stop = round(min(min(levels), last[2]) - 0.25 * a, 2)
            else:
                entry = round(last[2] - 0.01, 2)
                stop = round(max(max(levels), last[1]) + 0.25 * a, 2)
            max_risk = J.get("max_risk_pct_meta", 8)
        if setup:
            risk = round(abs(entry - stop), 2)
            risk_pct = risk / entry * 100
            # TP1: sell into strength at the next resistance (or support for shorts)
            zones = s["res"] if k == 1 else s["sup"]
            ahead = [z["p"] - z["width"] if k == 1 else z["p"] + z["width"] for z in zones]
            ahead = [p for p in ahead if (p - entry) * k > 0.5 * risk]
            if k == 1 and hi52 > entry + 0.5 * risk:
                ahead.append(hi52)
            ahead.sort(key=lambda p: p * k)
            if ahead and (ahead[0] - entry) * k / risk <= 3:
                tp1, m1 = ahead[0], "Next resistance" if k == 1 else "Next support"
            else:
                tp1, m1 = entry + k * 2 * risk, "2R swing target"
            tp2, m2 = entry + k * 3 * risk, "3R · stop moves to TP1 after TP1"
            if (tp2 - tp1) * k <= 0:
                tp2, m2 = tp1 + k * risk, "TP1 + 1R · stop moves to TP1 after TP1"
            rr1 = (tp1 - entry) * k / risk
            parts[5] = 20 if rr1 >= 2 else 12 if rr1 >= 1.5 else 6 if rr1 >= 1 else 0
            if risk_pct > max_risk:
                reasons.append("Stop is {:.1f}% away (max {}%)".format(risk_pct, max_risk))
            if risk_pct < 0.8:
                reasons.append("Stop is too tight to survive normal noise")
            if rr1 < J.get("min_rr1", 1.5):
                reasons.append("Next {} at ${:.2f} leaves only {:.2f}R".format(
                    "resistance" if k == 1 else "support", tp1, rr1))
            plan = {"entry": entry, "stop": stop, "tp1": round(tp1, 2), "tp2": round(tp2, 2), "risk": risk,
                    "rr1": round(rr1, 2), "rr2": round((tp2 - entry) * k / risk, 2), "method1": m1, "method2": m2,
                    "noChase": round(entry * (1 + 0.04 * k), 2), "trail10": round(s10, 2), "trail20": round(s20, 2),
                    "riskPct": round(risk_pct, 2)}
        score = sum(parts)
        if score < J.get("min_score", 65):
            reasons.append("Multi-Edge score below {}".format(J.get("min_score", 65)))
        regime_against = all(m["d"] == -k for m in market)
        if regime_against and parts[1] < 14:
            reasons.append("Market trends the other way and this is not a relative-strength leader")
        trs = sorted(max(b[1] - b[2], abs(b[1] - p[3]), abs(b[2] - p[3])) for p, b in zip(bars_full[-11:-1], bars_full[-10:]))
        tr10 = (trs[4] + trs[5]) / 2  # median, so one gap day does not hide a stock that has stopped moving
        if tr10 / c * 100 < J.get("min_atr_pct", 1.0):
            reasons.append("Price barely moves (median 10-day range under {}% of price, e.g. a pending takeover)".format(J.get("min_atr_pct", 1.0)))
        if s.get("shock"):
            reasons.append("Daily move above 15% in the last five sessions")
        if s.get("earn"):
            reasons.append("Earnings on {}".format(s["earnDate"]))
        if s.get("check", {}).get("status") == "mismatch":
            reasons.append("Price cross-check failed")
        if plan and not reasons:
            p = plan
            ok = (p["stop"] < p["entry"] < p["tp1"] < p["tp2"]) if k == 1 else (p["stop"] > p["entry"] > p["tp1"] > p["tp2"])
            if not ok:
                reasons.append("Level check failed")
        geo = {"tl": tl}
        if setup and setup.startswith("Tight"):
            geo["base"] = [base[0] - off, round(base[1], 2), round(base[2], 2), round(base[3], 2)]
        return {"score": score, "parts": parts, "reasons": reasons, "plan": plan if not reasons else None,
                "setup": setup, "edges": edges, "geo": geo, "regime": "against" if regime_against else "ok",
                "rs63": round(rs63, 2), "fromHigh": round((hi52 - c) / hi52 * 100, 2)}

    L, S = side_view(1), side_view(-1)
    pick = "L" if (L["score"] >= S["score"]) else "S"
    out = dict(L if pick == "L" else S)
    out["side"] = pick
    out["other"] = S["score"] if pick == "L" else L["score"]
    return out
