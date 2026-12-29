"""Is it cheap right now? Usage: python3 example_client.py <base-url>"""
import json, sys, urllib.request
from datetime import datetime, timezone
base = sys.argv[1].rstrip("/")
now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
days = json.load(urllib.request.urlopen(base + "/v1/index.json"))["days"]
for day in reversed(days):
    for h in json.load(urllib.request.urlopen(f"{base}/v1/signal/{day}.json"))["hours"]:
        if h["start"] <= now < h["end"]:
            print(h["band"], h["price_eur_mwh"], "EUR/MWh")
            sys.exit()
print("no current signal: use your default schedule")
