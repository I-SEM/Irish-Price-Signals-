"""How far SEMO's four-day wind forecast has been out, by days ahead. Writes public/data/wind_errors.json.
Run from the repo root: python3 tools/wind_backtest.py"""
import json, re, sys, urllib.parse
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
sys.path.insert(0, ".")
import build
DUB = ZoneInfo("Europe/Dublin")
TD = [.964, .972, .951, 1.005, .988, .958, .903, .873, .841, .79, .758, .662]   # same turn-down factors as the page

def actual(chart, area, a, b):
    q = urllib.parse.urlencode({"region": "ROI", "chartType": chart, "dateRange": "month",
        "dateFrom": a.strftime("%d-%b-%Y 00:00"), "dateTo": b.strftime("%d-%b-%Y 23:59"), "areas": area})
    rows = json.loads(build.get("https://www.smartgriddashboard.com/api/chart/?" + q))["Rows"]
    return {datetime.strptime(r["EffectiveTime"], "%d-%b-%Y %H:%M:%S"): r["Value"] for r in rows if r["Value"] is not None}

end = datetime.now(DUB).date() - timedelta(days=1)
wind, demand = {}, {}
a = date(2026, 10, 1)
while a <= end:
    b = min(end, (a.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1))
    wind.update(actual("wind", "windactual", a, b)); demand.update(actual("demand", "demandactual", a, b))
    a = b + timedelta(days=1)

# one forecast a day: the last one published by 12:00
issues = {}
items = [i for p in (1, 2) for i in json.loads(build.get(build.API + f"?DPuG_ID=BM-013&page_size=500&page={p}&sort_by=PublishTime&order_by=DESC"))["items"]]
for it in items:
    t = datetime.fromisoformat(it["PublishTime"])
    if t.hour < 12 and (t.date() not in issues or t > issues[t.date()][0]):
        issues[t.date()] = (t, it["ResourceName"])

errors = {0: [], 1: [], 2: [], 3: []}
for d, (_, name) in sorted(issues.items()):
    fc = {}
    for m in re.finditer(r' StartTime="([^"]+)"[^>]*LoadForecastROI="([-\d.]+)"', build.get(build.DOC + name)):
        t = datetime.fromisoformat(m[1]).replace(tzinfo=timezone.utc).astimezone(DUB).replace(tzinfo=None)
        fc[t] = float(m[2])
    for lead in errors:
        day = d + timedelta(days=lead)
        ts = [t for t in fc if t.date() == day and t in wind and t in demand]
        if len(ts) < 86:
            continue
        dem = sum(demand[t] for t in ts)
        f = sum(fc[t] * TD[min(11, int(fc[t] / demand[t] * 10))] for t in ts) / dem
        errors[lead].append(round(sum(wind[t] for t in ts) / dem - f, 4))

days = sorted(issues)
build.write("public/data/wind_errors.json", {"from": days[0].isoformat(), "to": end.isoformat(), "errors": errors})
for k, e in errors.items():
    print("lead", k, "n", len(e), "bias %.3f" % (sum(e) / len(e)), "mean abs %.3f" % (sum(map(abs, e)) / len(e)))
shares = []
for i in range((end - date(2026, 10, 1)).days + 1):
    day = date(2026, 10, 1) + timedelta(days=i)
    ts = [t for t in wind if t.date() == day and t in demand]
    if ts: shares.append(sum(wind[t] for t in ts) / sum(demand[t] for t in ts))
print("actual days", len(shares), "green", sum(s >= .5 for s in shares), "amber", sum(.3 <= s < .5 for s in shares), "red", sum(s < .3 for s in shares))
