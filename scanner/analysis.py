"""Pure end-of-day analysis: indicators, pivot zones, patterns, scores and trade plans.

Every function here works on plain lists of daily bars so it can be tested offline.
A bar is [open, high, low, close, volume]. Lists are oldest first.
"""
from __future__ import annotations

import math
from datetime import date

WINDOW = 252  # sessions kept for charts, pivots and checks

PART_MAX = [28, 15, 12, 15, 10, 15, 5]
PART_NAMES = ["Trend alignment", "Relative strength", "Entry location", "Candle & pattern",
              "Volume", "Target room", "Market & slope"]


# ---------------------------------------------------------------- indicators
def ema(values, n):
    out, k = [], 2 / (n + 1)
    f = values[0]
    for v in values:
        f += (v - f) * k
        out.append(f)
    return out


def sma(values, n):
    if len(values) < n:
        return None
    return sum(values[-n:]) / n


def true_ranges(bars):
    tr = []
    for i, b in enumerate(bars):
        if i == 0:
            tr.append(b[1] - b[2])
        else:
            pc = bars[i - 1][3]
            tr.append(max(b[1] - b[2], abs(b[1] - pc), abs(b[2] - pc)))
    return tr


def atr(bars, n=14):
    tr = true_ranges(bars)
    return sum(tr[-n:]) / n


def rsi(closes, n=14):
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    ag, al = gains / n, losses / n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
    if al == 0:
        return 100.0
    return 100 - 100 / (1 + ag / al)


def linfit(values):
    """Least squares fit. Returns (start value, end value, r squared)."""
    n = len(values)
    mid = (n - 1) / 2
    avg = sum(values) / n
    sxx = sum((i - mid) ** 2 for i in range(n))
    m = sum((i - mid) * y for i, y in enumerate(values)) / sxx
    b0, b1 = avg - m * mid, avg + m * mid
    ss_tot = sum((y - avg) ** 2 for y in values) or 1e-12
    ss_res = sum((y - (avg + m * (i - mid))) ** 2 for i, y in enumerate(values))
    return b0, b1, 1 - ss_res / ss_tot


def trend_state(closes, fast, slow, lookback):
    """+1 uptrend, -1 downtrend, 0 mixed (close vs fast EMA vs slow EMA, fast EMA slope)."""
    ef, es = ema(closes, fast), ema(closes, slow)
    c = closes[-1]
    if c > ef[-1] > es[-1] and ef[-1] > ef[-1 - lookback]:
        return 1
    if c < ef[-1] < es[-1] and ef[-1] < ef[-1 - lookback]:
        return -1
    return 0


def weekly_beta(dates, closes, bench_dates, bench_closes, weeks=52):
    """Beta from weekly (last session of each week) returns over `weeks` weeks, like TradingView's Beta 1Y."""
    def wk(ds, cs):
        out = {}
        for d, c in zip(ds, cs):
            out[date.fromisoformat(d).isocalendar()[:2]] = c
        return out
    a, b = wk(dates, closes), wk(bench_dates, bench_closes)
    keys = sorted(set(a) & set(b))[-(weeks + 1):]
    if len(keys) < 30:
        return None
    ra = [a[keys[i]] / a[keys[i - 1]] - 1 for i in range(1, len(keys))]
    rb = [b[keys[i]] / b[keys[i - 1]] - 1 for i in range(1, len(keys))]
    m = len(ra)
    ma, mb = sum(ra) / m, sum(rb) / m
    var = sum((y - mb) ** 2 for y in rb)
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / var if var else None


def beta(closes, bench_closes, n=252):
    a = closes[-(n + 1):]
    b = bench_closes[-(n + 1):]
    m = min(len(a), len(b)) - 1
    if m < 60:
        return None
    ra = [a[-m + i] / a[-m + i - 1] - 1 for i in range(m)]
    rb = [b[-m + i] / b[-m + i - 1] - 1 for i in range(m)]
    ma, mb = sum(ra) / m, sum(rb) / m
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / m
    var = sum((y - mb) ** 2 for y in rb) / m
    return cov / var if var else None


def weekly_bars(dates, bars):
    """Group daily bars by ISO week, label with the week's last session, drop a partial first week."""
    weeks, cur, key = [], None, None
    for d, b in zip(dates, bars):
        k = date.fromisoformat(d).isocalendar()[:2]
        if k != key:
            if cur:
                weeks.append(cur)
            cur, key = [d, b[0], b[1], b[2], b[3], b[4]], k
        else:
            cur[0] = d
            cur[2] = max(cur[2], b[1])
            cur[3] = min(cur[3], b[2])
            cur[4] = b[3]
            cur[5] += b[4]
    if cur:
        weeks.append(cur)
    # first week is partial unless it starts on its first trading weekday (Mon)
    if weeks and date.fromisoformat(dates[0]).weekday() != 0:
        weeks = weeks[1:]
    return weeks


# ---------------------------------------------------------------- pivots and zones
def pivot_zones(bars, a, close, span=3):
    """Seven-bar pivots grouped into zones no wider than 0.70 ATR."""
    n = len(bars)
    piv = []
    for i in range(span, n - span):
        h, l = bars[i][1], bars[i][2]
        if all(h > bars[j][1] for j in range(i - span, i + span + 1) if j != i):
            piv.append((h, i))
        if all(l < bars[j][2] for j in range(i - span, i + span + 1) if j != i):
            piv.append((l, i))
    hi_i = max(range(n), key=lambda i: bars[i][1])
    lo_i = min(range(n), key=lambda i: bars[i][2])
    for p, i in ((bars[hi_i][1], hi_i), (bars[lo_i][2], lo_i)):
        if (p, i) not in piv:
            piv.append((p, i))
    piv.sort()
    groups, cur = [], []
    for p, i in piv:
        if cur and p - cur[0][0] > 0.70 * a:
            groups.append(cur)
            cur = []
        cur.append((p, i))
    if cur:
        groups.append(cur)
    zones = []
    width = round(0.16 * a, 2)
    for g in groups:
        prices = sorted(p for p, _ in g)
        m = len(prices)
        med = prices[m // 2] if m % 2 else (prices[m // 2 - 1] + prices[m // 2]) / 2
        idx = max(i for _, i in g)
        age = n - 1 - idx
        extreme = any(i in (hi_i, lo_i) for _, i in g)
        if m == 1 and age > 65 and not extreme:
            continue
        zones.append({"p": round(med, 2), "hits": m, "age": age, "idx": idx, "width": width})
    sup = sorted([z for z in zones if z["p"] < close], key=lambda z: -z["p"])[:3]
    res = sorted([z for z in zones if z["p"] > close], key=lambda z: z["p"])[:3]
    return sup, res, zones


# ---------------------------------------------------------------- patterns
def find_pattern(bars, a, d, zones_all):
    """First qualifying daily pattern. Returns (name, why, ps, lines)."""
    n = len(bars)
    c = bars[-1][3]
    closes = [b[3] for b in bars]
    prior = bars[-21:-1]
    hi20, lo20 = max(b[1] for b in prior), min(b[2] for b in prior)
    if c > hi20:
        return ("20D breakout", "Close cleared the prior 20-session high of ${:.2f}.".format(hi20), 1,
                [[[n - 21, round(hi20, 2)], [n - 1, round(hi20, 2)]]])
    if c < lo20:
        return ("20D breakdown", "Close fell below the prior 20-session low of ${:.2f}.".format(lo20), -1,
                [[[n - 21, round(lo20, 2)], [n - 1, round(lo20, 2)]]])

    # double top / bottom using 7-bar pivots in the last 60 sessions
    span = 3
    highs, lows = [], []
    for i in range(max(span, n - 60), n - span):
        h, l = bars[i][1], bars[i][2]
        if all(h > bars[j][1] for j in range(i - span, i + span + 1) if j != i):
            highs.append(i)
        if all(l < bars[j][2] for j in range(i - span, i + span + 1) if j != i):
            lows.append(i)
    for kind, pts, val, sign in (("top", highs, 1, -1), ("bottom", lows, 2, 1)):
        if len(pts) < 2:
            continue
        i2 = pts[-1]
        for i1 in reversed(pts[:-1]):
            if i2 - i1 < 6:
                continue
            p1, p2 = bars[i1][val], bars[i2][val]
            if abs(p1 - p2) > 0.5 * a or n - 1 - i2 > 20:
                continue
            span_bars = bars[i1:]
            if kind == "top" and max(b[1] for b in span_bars) > max(p1, p2) + 0.25 * a:
                continue
            if kind == "bottom" and min(b[2] for b in span_bars) < min(p1, p2) - 0.25 * a:
                continue
            mid = bars[i1:i2 + 1]
            neck = min(b[2] for b in mid) if kind == "top" else max(b[1] for b in mid)
            swing = abs(max(p1, p2) - neck) if kind == "top" else abs(neck - min(p1, p2))
            if swing < 1.6 * a:
                continue
            # price must still sit between the neckline and the twin pivots
            if kind == "top" and not (neck <= c <= max(p1, p2) + 0.5 * a):
                continue
            if kind == "bottom" and not (min(p1, p2) - 0.5 * a <= c <= neck):
                continue
            name = "Double top" if kind == "top" else "Double bottom"
            why = ("Two {}s near ${:.2f} and ${:.2f}, {} sessions apart, with a ${:.2f} neckline. "
                   "Unconfirmed until the neckline breaks.").format(
                "high" if kind == "top" else "low", p1, p2, i2 - i1, neck)
            return (name, why, sign, [[[i1, round(p1, 2)], [i2, round(p2, 2)]],
                                      [[i1, round(neck, 2)], [n - 1, round(neck, 2)]]])
            break

    # compression across five 5-session blocks
    blocks = [bars[n - 25 + 5 * j: n - 20 + 5 * j] for j in range(5)]
    bh = [max(b[1] for b in blk) for blk in blocks]
    bl = [min(b[2] for b in blk) for blk in blocks]
    rng = [h - l for h, l in zip(bh, bl)]
    if rng[-1] < rng[0] * 0.75 and sum(rng[3:]) < sum(rng[:2]):
        uh0, uh1, _ = linfit(bh)
        lh0, lh1, _ = linfit(bl)
        if uh1 < uh0 and lh1 > lh0:
            name = "Symmetrical triangle"
        elif uh1 < uh0 and lh1 < lh0:
            name = "Falling wedge"
        elif uh1 > uh0 and lh1 > lh0:
            name = "Rising wedge"
        else:
            name = None
        if name:
            return (name, "Possible compression across five 5-session ranges. A break is unconfirmed.", 0,
                    [[[n - 25, round(uh0, 2)], [n - 1, round(uh1, 2)]],
                     [[n - 25, round(lh0, 2)], [n - 1, round(lh1, 2)]]])

    # five-session retracement against the daily trend
    e20 = ema(closes, 20)[-1]
    last6 = closes[-6:]
    if d == 1 and closes[-1] < closes[-6] and abs(c - e20) <= 1.2 * a:
        j = max(range(6), key=lambda k: last6[k])
        return ("Pullback", "Price retraced against the daily trend toward the 20-day EMA.", 1,
                [[[n - 6 + j, round(last6[j], 2)], [n - 1, round(c, 2)]]])
    if d == -1 and closes[-1] > closes[-6] and abs(c - e20) <= 1.2 * a:
        j = min(range(6), key=lambda k: last6[k])
        return ("Relief rally", "Price bounced against the daily downtrend toward the 20-day EMA.", -1,
                [[[n - 6 + j, round(last6[j], 2)], [n - 1, round(c, 2)]]])

    # 25-session regression channel
    seg = closes[-25:]
    b0, b1, r2 = linfit(seg)
    if r2 >= 0.6 and abs(b1 - b0) >= 1.0 * a:
        step = (b1 - b0) / 24
        dev = [bars[n - 25 + i][1] - (b0 + step * i) for i in range(25)]
        dvl = [bars[n - 25 + i][2] - (b0 + step * i) for i in range(25)]
        up, dn = max(dev), min(dvl)
        name = "Rising channel" if b1 > b0 else "Falling channel"
        return (name, "Closes hug a 25-session regression line (R² {:.2f}).".format(r2), 1 if b1 > b0 else -1,
                [[[n - 25, round(b0 + up, 2)], [n - 1, round(b1 + up, 2)]],
                 [[n - 25, round(b0 + dn, 2)], [n - 1, round(b1 + dn, 2)]]])

    # tight 20-session range
    seg = bars[-20:]
    top, bot = max(b[1] for b in seg), min(b[2] for b in seg)
    if (top - bot) <= 4 * a:
        return ("Trading range", "Price held a ${:.2f}–${:.2f} band for 20 sessions.".format(bot, top), 0,
                [[[n - 20, round(top, 2)], [n - 1, round(top, 2)]], [[n - 20, round(bot, 2)], [n - 1, round(bot, 2)]]])

    return ("No clear pattern", "No breakout, defined retracement or qualifying formation.", 0, [])


# ---------------------------------------------------------------- plans and scores
def _barriers(zones, k, beyond):
    """Zones ahead of a price in direction k that qualify as barriers, nearest first."""
    out = []
    for z in zones:
        if not (z["hits"] >= 2 or z["age"] <= 45):
            continue
        near = z["p"] - z["width"] if k == 1 else z["p"] + z["width"]
        if (k == 1 and z["p"] + z["width"] > beyond) or (k == -1 and z["p"] - z["width"] < beyond):
            out.append((near, z))
    out.sort(key=lambda x: x[0] * k)
    return out


def build_plan(s, k, zones_all, rules):
    """Candidate plan for side k (+1 long, -1 short) and any rule failures it hits itself."""
    b = s["bars"][-1]
    a = s["atr"]
    if k == 1:
        entry = round(b[1] + 0.01, 2)
        stop = round(b[2] - 0.15 * a, 2)
    else:
        entry = round(b[2] - 0.01, 2)
        stop = round(b[1] + 0.15 * a, 2)
    risk = round(abs(entry - stop), 2)
    reasons = []
    bars_ahead = _barriers(zones_all, k, entry)
    inside = any(z["p"] - z["width"] <= entry <= z["p"] + z["width"] and (z["hits"] >= 2 or z["age"] <= 45)
                 for z in zones_all)
    if inside:
        reasons.append("Trigger inside a pivot zone")
    if risk <= 0:
        return None, ["Signal range outside risk limits"], None
    if not (rules["risk_atr_min"] * a <= risk <= rules["risk_atr_max"] * a):
        reasons.append("Signal range outside risk limits")
    ahead = [(near, z) for near, z in bars_ahead if (near - entry) * k > 0]
    barrier = ahead[0] if ahead else None
    if barrier and (barrier[0] - entry) * k / risk <= rules["tp1_barrier_max_r"]:
        tp1, m1 = barrier[0], "Pivot zone"
    else:
        tp1, m1 = entry + k * rules["tp1_default_r"] * risk, "{:g}R target".format(rules["tp1_default_r"])
    rr1 = (tp1 - entry) * k / risk
    tp2 = None
    for near, z in ahead:
        r = (near - entry) * k / risk
        if r >= rr1 + 0.45:
            if r > rules["tp2_cap_r"]:
                tp2, m2 = entry + k * rules["tp2_cap_r"] * risk, "{:g}R cap".format(rules["tp2_cap_r"])
            else:
                tp2, m2 = near, "Pivot zone"
            break
    if tp2 is None:
        tp2, m2 = entry + k * rules["tp2_default_r"] * risk, "{:g}R projection".format(rules["tp2_default_r"])
    rr2 = (tp2 - entry) * k / risk
    if rr1 < rules["min_rr1"]:
        what = "resistance" if k == 1 else "support"
        reasons.append("Next {} at ${:.2f} leaves {:.2f}R to the near edge".format(what, barrier[1]["p"], rr1)
                       if barrier else "TP1 room below {:g}R".format(rules["min_rr1"]))
    elif rr2 < rules["min_rr2"]:
        reasons.append("TP2 room below {:g}R".format(rules["min_rr2"]))
    plan = {"entry": round(entry, 2), "stop": round(stop, 2), "tp1": round(tp1, 2), "tp2": round(tp2, 2),
            "risk": risk, "rr1": round(rr1, 2), "rr2": round(rr2, 2), "method1": m1, "method2": m2}
    return plan, reasons, (barrier[1]["p"] if barrier else None)


def sanity_check(plan, k, s):
    """Levels must be ordered and targets must not sit beyond the barrier they were taken from."""
    p = plan
    if k == 1:
        ok = p["stop"] < p["entry"] < p["tp1"] < p["tp2"]
    else:
        ok = p["stop"] > p["entry"] > p["tp1"] > p["tp2"]
    ok = ok and p["risk"] > 0 and all(math.isfinite(v) for v in (p["entry"], p["stop"], p["tp1"], p["tp2"]))
    ok = ok and all(z["p"] < s["p"] for z in s["sup"]) and all(z["p"] > s["p"] for z in s["res"])
    return ok


def candle_quality(b, k):
    o, h, l, c = b[:4]
    rngv = h - l
    if rngv <= 0:
        return 0, False
    pos = (c - l) / rngv if k == 1 else (h - c) / rngv
    beyond = (c > o) if k == 1 else (c < o)
    if beyond and pos >= 0.6:
        return 5 + round(3 * (pos - 0.6) / 0.4), True
    if beyond:
        return 3, False
    return (1 if pos >= 0.5 else 0), False


def score_side(s, k, market, zones_all, rules):
    parts = [0] * 7
    reasons = []
    d, w = s["d"], s["w"]
    # trend
    parts[0] = (16 if d == k else 6 if d == 0 else 0) + (12 if w == k else 5 if w == 0 else 0)
    if d == 0:
        reasons.append("Daily trend is mixed")
    elif d != k:
        reasons.append("Daily trend points the other way")
    if w == -k:
        reasons.append("Weekly trend points the other way")
    # relative strength
    parts[1] = max(0, min(15, round(7.5 + 0.85 * s["rs"] * k)))
    # entry location
    dist = s["ext"] * k
    if 0 <= dist <= 1.65:
        parts[2] = 12
    elif dist > 1.65:
        parts[2] = max(0, 12 - round((dist - 1.65) * 5))
    else:
        parts[2] = max(0, 12 - round(-dist * 6))
    if abs(s["ext"]) > rules["max_ext_atr"]:
        reasons.append("Price is more than {:g} ATR from the 20-day EMA".format(rules["max_ext_atr"]))
    # candle & pattern
    cq, good = candle_quality(s["bars"][-1], k)
    patt = 7 if s["ps"] == k else 3 if (s["ps"] == 0 and s["nameP"] != "No clear pattern") else 0
    parts[3] = min(15, cq + patt)
    if not good:
        reasons.append("Weak signal candle")
    # volume
    if s["chg"] * k > 0:
        parts[4] = min(10, round(6 * s["rv"]))
    else:
        parts[4] = min(5, round(3 * s["rv"]))
    if s["rv"] < rules["min_rvol"]:
        reasons.append("Relative volume below {:g}×".format(rules["min_rvol"]))
    if s["avgD"] < rules["min_turnover_musd"]:
        reasons.append("Turnover below ${:g}M a day".format(rules["min_turnover_musd"]))
    # plan / target room
    plan, preasons, barrier = build_plan(s, k, zones_all, rules)
    reasons += preasons
    if plan and plan["rr1"] >= rules["min_rr1"] and plan["rr2"] >= rules["min_rr2"]:
        parts[5] = 15
    elif plan and plan["rr1"] >= 1:
        parts[5] = 9
    elif plan and plan["rr1"] >= 0.5:
        parts[5] = 4
    # market & slope
    for m in market:
        parts[6] += 2 if m["d"] == k else 1 if m["d"] == 0 else 0
    parts[6] += 1 if s["slope"] * k > 0 else 0
    score = sum(parts)
    if score < rules["min_score"]:
        reasons.append("Score below {}".format(rules["min_score"]))
    if s.get("shock"):
        reasons.append("Daily move above 15% in the last five sessions")
    if s.get("earn"):
        reasons.append("Earnings on {}".format(s["earnDate"]))
    if s.get("check", {}).get("status") == "mismatch":
        reasons.append("Price cross-check failed")
    if plan and not reasons and not sanity_check(plan, k, s):
        reasons.append("Level check failed")
    regime_against = all(m["d"] == -k for m in market)
    if plan and not reasons and regime_against and rules.get("block_against_regime"):
        reasons.append("SPY and QQQ both trend against this side")
    keep = plan if not reasons else None
    return {"score": score, "parts": parts, "reasons": reasons, "plan": keep,
            "barrier": barrier, "regime": "against" if regime_against else "ok"}


def analyse(t, dates, bars_full, spy_closes_full, market, rules, meta=None):
    """Return the item dict consumed by the site. bars_full may be longer than WINDOW."""
    meta = meta or {}
    closes_full = [b[3] for b in bars_full]
    bars = bars_full[-WINDOW:]
    ds = dates[-WINDOW:]
    closes = [b[3] for b in bars]
    a = atr(bars_full)
    c = closes[-1]
    e20 = ema(closes_full, 20)[-1]
    e50 = ema(closes_full, 50)[-1]
    s200 = sma(closes_full, 200)
    d = trend_state(closes_full, 20, 50, 5)
    wk_full = weekly_bars(dates[-len(bars_full):], bars_full)
    w = trend_state([x[4] for x in wk_full], 10, 20, 2) if len(wk_full) > 22 else 0
    weekly = wk_full[-52:]
    ret = (c / closes[-21] - 1) * 100
    spy_ret = (spy_closes_full[-1] / spy_closes_full[-21] - 1) * 100
    prev20 = [b[4] for b in bars[-21:-1]]
    rv = bars[-1][4] / (sum(prev20) / 20) if sum(prev20) else 0
    avgD = sum(b[3] * b[4] for b in bars[-20:]) / 20 / 1e6
    chg = (c / closes[-2] - 1) * 100
    shock = any(abs(closes[-i] / closes[-i - 1] - 1) > 0.15 for i in range(1, 6))
    b0, b1, _ = linfit(closes[-50:])
    n = len(bars)
    sup, res, zones_all = pivot_zones(bars, a, c)
    nameP, why, ps, lines = find_pattern(bars, a, d, zones_all)
    s = {
        "t": t, "name": meta.get("name", t), "ex": meta.get("ex", ""), "sector": meta.get("sector", ""),
        "mcap": meta.get("mcap"), "beta": meta.get("beta"),
        "bars": [[round(x, 2) for x in b[:4]] + [int(b[4])] for b in bars],
        "weekly": [[x[0]] + [round(v, 2) for v in x[1:5]] + [int(x[5])] for x in weekly],
        "vol": int(bars[-1][4]), "rv": round(rv, 3), "chg": round(chg, 2), "d": d, "w": w, "p": round(c, 2),
        "atr": round(a, 2), "e20": round(e20, 2), "e50": round(e50, 2), "sma": round(s200, 2) if s200 else None,
        "rsi": round(rsi(closes_full), 2), "ret": round(ret, 2), "rs": round(ret - spy_ret, 2),
        "ext": round((c - e20) / a, 2) if a else 0, "nameP": nameP, "why": why, "ps": ps, "lines": lines,
        "sup": sup, "res": res, "trend": [[n - 50, round(b0, 2)], [n - 1, round(b1, 2)]],
        "slope": round((b1 - b0) / c * 100, 2), "avgD": round(avgD, 2), "shock": shock,
        "earn": bool(meta.get("earnDate")), "earnDate": meta.get("earnDate"),
        "check": meta.get("check", {"status": "unverified"}), "ohlc": len(bars),
        "sources": meta.get("sources", {}),
    }
    if market is None:  # benchmark itself
        return s
    s["side"] = {"L": score_side(s, 1, market, zones_all, rules), "S": score_side(s, -1, market, zones_all, rules)}
    s["pick"] = "L" if s["side"]["L"]["score"] >= s["side"]["S"]["score"] else "S"
    s["pickscore"] = s["side"][s["pick"]]["score"]
    return s


def passes_filter(dates, bars_full, spy_dates, spy_closes_full, mcap, f):
    """Replicates the TradingView 'Main Stage' screen. Returns (ok, beta, turnover)."""
    closes = [b[3] for b in bars_full]
    if len(closes) < 200:
        return False, None, None
    s200 = sma(closes, 200)
    bt = weekly_beta(dates, closes, spy_dates, spy_closes_full, 52)
    turnover = sum(b[3] * b[4] for b in bars_full[-f["turnover_sessions"]:])
    ok = (closes[-1] > s200 if f.get("price_above_sma200") else True) \
        and (mcap or 0) > f["min_market_cap"] \
        and bt is not None and bt > f["min_beta_1y"] \
        and turnover > f["min_turnover_1m"]
    return ok, bt, turnover
