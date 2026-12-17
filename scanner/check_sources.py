"""Diagnostic: shows whether each cross-check source answers from this machine, and what Nasdaq has for today."""
import sys
from datetime import date, timedelta

import requests

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*"}
end = date.today() + timedelta(days=1)
start = end - timedelta(days=40)
for t in (sys.argv[1:] or ["AAPL", "BRK-B"]):
    s = t.replace("-", ".")
    urls = {
        "nasdaq-hist": "https://api.nasdaq.com/api/quote/{}/historical?assetclass=stocks&fromdate={}&todate={}&limit=3".format(s, start, end),
        "nasdaq-info": "https://api.nasdaq.com/api/quote/{}/info?assetclass=stocks".format(s),
        "nasdaq-summary": "https://api.nasdaq.com/api/quote/{}/summary?assetclass=stocks".format(s),
        "nasdaq-chart": "https://api.nasdaq.com/api/quote/{}/chart?assetclass=stocks".format(s),
    }
    for name, url in urls.items():
        try:
            r = requests.get(url, headers=UA, timeout=12)
            txt = r.text
            if name == "nasdaq-chart":
                j = r.json().get("data") or {}
                txt = repr({k: v for k, v in j.items() if k != "chart"}) + " last points: " + repr((j.get("chart") or [])[-2:])
            print(t, name, r.status_code, txt[:900])
        except Exception as e:  # noqa: BLE001
            print(t, name, "ERROR", e)
