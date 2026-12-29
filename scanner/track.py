"""Scores past conditional plans against the bars that came after them.

Rules (conservative, no intraday data):
- A plan is valid only for the next session. A gap open through the trigger is skipped.
- If the trigger and the stop both trade that session, the plan counts as stopped.
- After the trigger, if the stop and a target trade on the same bar, the stop is assumed first.
- R assumes half the position exits at TP1 and half at TP2. After TP1 the stop on the other half
  moves to TP1 (from the next session; a gap through it fills at the open). Trades still open after max_hold sessions are closed at that close.
"""
from __future__ import annotations


def evaluate(rec, dates, bars, max_hold):
    """rec has date, side, entry, stop, tp1, tp2. dates/bars: full daily series for the ticker."""
    k = 1 if rec["side"] == "L" else -1
    try:
        i0 = dates.index(rec["date"])
    except ValueError:
        return {"outcome": "No data"}
    after = list(zip(dates[i0 + 1:], bars[i0 + 1:]))
    if not after:
        return {"outcome": "Pending"}
    e, st, t1, t2 = rec["entry"], rec["stop"], rec["tp1"], rec["tp2"]
    risk = abs(e - st)
    d1, b1 = after[0]
    o, h, l, c = b1[:4]
    if (k == 1 and o > e) or (k == -1 and o < e):
        return {"outcome": "Gap skipped", "triggerDate": None, "r": 0}
    trig = (h >= e) if k == 1 else (l <= e)
    if not trig:
        return {"outcome": "Not triggered", "r": 0}
    hit_stop = lambda b: (b[2] <= st) if k == 1 else (b[1] >= st)  # noqa: E731
    hit = lambda b, x: (b[1] >= x) if k == 1 else (b[2] <= x)  # noqa: E731
    if hit_stop(b1):
        return {"outcome": "Stopped", "triggerDate": d1, "exitDate": d1, "r": -1.0, "tp1Hit": False}
    r1, r2 = (t1 - e) * k / risk, (t2 - e) * k / risk
    tp1 = False
    for j, (d, b) in enumerate(after):
        if tp1:
            # after TP1 the stop on the second half moves to TP1; a gap through it fills at the open
            if (k == 1 and b[2] <= t1) or (k == -1 and b[1] >= t1):
                fill = min(b[0], t1) if k == 1 else max(b[0], t1)
                r = 0.5 * r1 + 0.5 * (fill - e) * k / risk
                return {"outcome": "TP1 then stop at TP1", "triggerDate": d1, "exitDate": d,
                        "r": round(r, 2), "tp1Hit": True}
        elif j > 0 and hit_stop(b):
            return {"outcome": "Stopped", "triggerDate": d1, "exitDate": d, "r": -1.0, "tp1Hit": False}
        if hit(b, t2):
            return {"outcome": "TP2", "triggerDate": d1, "exitDate": d, "r": round(0.5 * r1 + 0.5 * r2, 2), "tp1Hit": True}
        if not tp1 and hit(b, t1):
            tp1 = True  # the moved stop applies from the next session: one daily bar cannot show the order
        if j + 1 >= max_hold:
            m = (b[3] - e) * k / risk
            r = 0.5 * r1 + 0.5 * m if tp1 else m
            return {"outcome": "TP1 then time exit" if tp1 else "Time exit", "triggerDate": d1, "exitDate": d,
                    "r": round(r, 2), "tp1Hit": tp1}
    last = after[-1][1][3]
    m = (last - e) * k / risk
    return {"outcome": "Open · TP1 hit" if tp1 else "Open", "triggerDate": d1,
            "r": round(0.5 * r1 + 0.5 * m if tp1 else m, 2), "tp1Hit": tp1, "mark": round(last, 2)}


SCORING = 2  # 2: stop on the second half moves to TP1 once TP1 is hit

FINAL = {"Gap skipped", "Not triggered", "Stopped", "TP1 then stop", "TP1 then stop at TP1", "TP2", "TP1 then time exit", "Time exit"}


def summary(records):
    """Rates use every triggered plan, open ones included, so a TP1 hit counts as soon as it happens.
    Average R uses closed trades only, because open trades have no final result yet."""
    done = [r for r in records if r.get("outcome") in FINAL]
    opened = [r for r in records if str(r.get("outcome", "")).startswith("Open")]
    closed = [r for r in done if r["outcome"] not in ("Gap skipped", "Not triggered")]
    trig = closed + opened
    n, nc = len(trig), len(closed)
    tp1 = sum(1 for r in trig if r.get("tp1Hit"))
    tp2 = sum(1 for r in trig if r["outcome"] == "TP2")
    stopped = sum(1 for r in trig if r["outcome"] == "Stopped")
    return {
        "plans": len(records), "closed": len(done), "triggered": n, "closedTrades": nc,
        "open": len(opened),
        "notTriggered": sum(1 for r in done if r["outcome"] in ("Gap skipped", "Not triggered")),
        "tp1Rate": round(100 * tp1 / n, 1) if n else None,
        "tp2Rate": round(100 * tp2 / n, 1) if n else None,
        "stopRate": round(100 * stopped / n, 1) if n else None,
        "avgR": round(sum(r["r"] for r in closed) / nc, 2) if nc else None,
    }
