"""Diagnostic: shows whether each cross-check source answers from this machine."""
import sys
from datetime import date, timedelta

import requests

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json, text/plain, */*"}
end = date.today()
start = end - timedelta(days=40)
for t in (sys.argv[1:] or ["AAPL", "BRK-B"]):
    urls = {
        "cboe": "https://cdn.cboe.com/api/global/delayed_quotes/charts/historical/{}.json".format(t.replace("-", ".")),
        "stooq": "https://stooq.com/q/d/l/?s={}.us&i=d&d1={:%Y%m%d}&d2={:%Y%m%d}".format(t.lower(), start, end),
        "nasdaq": "https://api.nasdaq.com/api/quote/{}/historical?assetclass=stocks&fromdate={}&todate={}&limit=30".format(
            t.replace("-", "."), start, end),
    }
    for name, url in urls.items():
        try:
            r = requests.get(url, headers=UA, timeout=12)
            print(t, name, r.status_code, repr(r.text[:300]))
        except Exception as e:  # noqa: BLE001
            print(t, name, "ERROR", e)
