"""Build the static price-signal API into ./public (standard library only)."""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

API = "https://reports.sem-o.com/api/v1/documents/static-reports"
DOC = "https://reports.sem-o.com/documents/"
OUT = "public/v1"
DAYS = 30

def get(url):
    for attempt in range(4):
        try:
            return urllib.request.urlopen(url, timeout=60).read().decode()
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)

def listing(report, n):
    q = f"?DPuG_ID={report}&page_size={n}&sort_by=PublishTime&order_by=DESC"
    return json.loads(get(API + q))["items"]

def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")

def signal(xml):
    areas = xml.split("<BiddingAreaTimeSeries>")[1:]
    xml_head = xml.split("<BiddingAreaTimeSeries>")[0]
    xml = xml_head + next(a for a in areas if "10YIE-1001A00010" in a)   # Ireland series
    start = re.search(r'DocumentTimeInterval v="([^/"]+)/', xml)[1]
    t0 = datetime.strptime(start, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
    prices = [float(x) for x in re.findall(r'MarketPriceRoundedAmount v="([-\d.]+)"', xml)]
    if not 23 <= len(prices) <= 25:
        raise ValueError(f"expected 23-25 hourly prices, got {len(prices)}")
    order = sorted(range(len(prices)), key=lambda i: (prices[i], i))
    rank = {i: r + 1 for r, i in enumerate(order)}
    hours = [{
        "start": iso(t0 + timedelta(hours=i)),
        "end": iso(t0 + timedelta(hours=i + 1)),
        "price_eur_mwh": p,
        "price_c_kwh": round(p / 10, 3),
        "rank": rank[i],
        "band": "cheap" if rank[i] <= 6 else "dear" if rank[i] > len(prices) - 6 else "normal",
    } for i, p in enumerate(prices)]
    def block(n):
        s = min(range(len(prices) - n + 1), key=lambda i: sum(prices[i:i + n]))
        return {"start": hours[s]["start"], "end": hours[s + n - 1]["end"],
                "average_eur_mwh": round(sum(prices[s:s + n]) / n, 2)}
    created = re.search(r'CreationDateTime v="([^"]+)"', xml)[1]
    return {
        "trading_day": (t0 + timedelta(hours=2)).strftime("%Y-%m-%d"),
        "market": "SEM day-ahead, hourly reference price (wholesale, not a retail tariff)",
        "published": created,
        "currency": "EUR",
        "cheapest_block": {f"{n}h": block(n) for n in (2, 3, 4)},
        "hours": hours,
    }

def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=1)

def co2(day):
    q = urllib.parse.urlencode({"region": "ROI", "chartType": "co2", "dateRange": "day",
        "dateFrom": day + " 00:00", "dateTo": day + " 23:59", "areas": "co2intensity"})
    rows = json.loads(get("https://www.smartgriddashboard.com/api/chart/?" + q))["Rows"]
    return [[r["EffectiveTime"][12:17], r["Value"]] for r in rows if r["Value"] is not None]

def system():
    """Day-ahead forecasts (SEMO) and today's actuals (EirGrid) for the story page."""
    out = {"generated": iso(datetime.now(timezone.utc)), "ahead": [], "today": {}}
    try:
        def doc(report):
            return get(DOC + listing(report, 1)[0]["ResourceName"])
        wind = {m[1]: float(m[2]) for m in re.finditer(
            r' StartTime="([^"]+)"[^>]*LoadForecastROI="([-\d.]+)"', doc("BM-013"))}   # ROI wind, despite the name
        load = {m[1]: float(m[2]) for m in re.finditer(
            r'<StartTime>([^<]+)</StartTime>.*?<LoadForecastROI>([-\d.]+)<', doc("BM-010"), re.S)}
        out["ahead"] = [{"start": t + "Z", "demand": load[t], "wind": wind[t]} for t in sorted(load) if t in wind]
    except Exception as e:
        print("forecast unavailable", e, file=sys.stderr)
    day = datetime.now(ZoneInfo("Europe/Dublin")).strftime("%d-%b-%Y")
    for key, chart, area, field in [("demand", "demand", "demandactual", None), ("wind", "wind", "windactual", None),
            ("wind_forecast", "wind", "windforecast", None), ("solar", "solar", "solaractual", None),
            ("imports", "interconnection", "interconnection", "INTER_NET_ROI")]:
        try:
            q = urllib.parse.urlencode({"region": "ROI", "chartType": chart, "dateRange": "day",
                "dateFrom": day + " 00:00", "dateTo": day + " 23:59", "areas": area})
            rows = json.loads(get("https://www.smartgriddashboard.com/api/chart/?" + q))["Rows"]
            out["today"][key] = [[r["EffectiveTime"][12:17], r["Value"]] for r in rows
                if r["Value"] is not None and (field is None or r["FieldName"] == field)]
        except Exception as e:
            print(key, "unavailable", e, file=sys.stderr)
    try:                                             # last complete day of grid CO2 intensity (g/kWh)
        y = (datetime.now(ZoneInfo("Europe/Dublin")) - timedelta(days=1)).strftime("%d-%b-%Y")
        out["co2_prev"] = {"date": y, "values": co2(y)}
    except Exception as e:
        print("co2 unavailable", e, file=sys.stderr)
    try:                                             # flows per link, + = into the island
        q = urllib.parse.urlencode({"region": "ALL", "chartType": "interconnection", "dateRange": "day",
            "dateFrom": day + " 00:00", "dateTo": day + " 23:59", "areas": "interconnection"})
        for r in json.loads(get("https://www.smartgriddashboard.com/api/chart/?" + q))["Rows"]:
            if r["Value"] is not None:
                out.setdefault("links", {}).setdefault(r["FieldName"], []).append([r["EffectiveTime"][12:17], r["Value"]])
    except Exception as e:
        print("links unavailable", e, file=sys.stderr)
    try:                                             # Britain: within-day market index price
        d = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        rows = json.loads(get("https://data.elexon.co.uk/bmrs/api/v1/datasets/MID?format=json"
            f"&from={d}T00:00Z&to={d}T23:59Z"))["data"]
        out["gb"] = sorted([r["startTime"], r["price"]] for r in rows if r["dataProvider"] == "APXMIDP" and r["volume"])
    except Exception as e:
        print("GB price unavailable", e, file=sys.stderr)
    out["eur_per_gbp"], out["fx_source"] = 1.17, "assumed"
    try:
        x = urllib.request.urlopen("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml", timeout=30).read().decode()
        out["eur_per_gbp"] = round(1 / float(re.search(r"currency='GBP' rate='([\d.]+)'", x)[1]), 4)
        out["fx_source"] = "ECB"
    except Exception as e:
        print("exchange rate assumed", e, file=sys.stderr)
    write(f"{OUT}/system.json", out)

def main():
    days = {}
    for item in listing("EA-025", DAYS):            # newest first
        try:
            s = signal(get(DOC + item["ResourceName"]))
        except (ValueError, StopIteration) as e:
            print("skipped", item["ResourceName"], e, file=sys.stderr)
            continue
        days.setdefault(s["trading_day"], s)         # keep the latest version of a day
    if not days:
        sys.exit("no day-ahead data")
    for d, s in days.items():
        write(f"{OUT}/signal/{d}.json", s)
    write(f"{OUT}/signal/latest.json", days[max(days)])
    write(f"{OUT}/history.json", [{"day": d,
        "average": round(sum(h["price_eur_mwh"] for h in days[d]["hours"]) / len(days[d]["hours"]), 2),
        "min": min(h["price_eur_mwh"] for h in days[d]["hours"]),
        "max": max(h["price_eur_mwh"] for h in days[d]["hours"])} for d in sorted(days)])
    rows = {}
    for item in listing("BM-026", 96):               # about two days, half-hourly
        x = get(DOC + item["ResourceName"])
        for r in re.finditer(r'StartTime="([^"]+)" EndTime="([^"]+)" NetImbalanceVolume="([-\d.]+)" ImbalanceSettlementPrice="([-\d.]+)"', x):
            niv = float(r[3])
            rows[r[1]] = {"start": r[1] + "Z", "end": r[2] + "Z", "price_eur_mwh": float(r[4]),
                          "net_imbalance_volume": niv, "system": "short" if niv > 0 else "long"}
    recent = [rows[k] for k in sorted(rows)]
    write(f"{OUT}/imbalance/latest.json", recent[-1])
    write(f"{OUT}/imbalance/recent.json", recent)
    write(f"{OUT}/index.json", {
        "generated": iso(datetime.now(timezone.utc)),
        "source": "SEMO (sem-o.com)",
        "days": sorted(days),
        "endpoints": ["v1/signal/latest.json", "v1/signal/{date}.json", "v1/imbalance/latest.json", "v1/imbalance/recent.json"]})
    system()
    print(len(days), "days; latest", max(days))

if __name__ == "__main__":
    main()
