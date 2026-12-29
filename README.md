# SEM price signal API

Open, read-only JSON for low carbon technology (heat pumps, EV chargers, batteries).

## Publish (once)
1. Create a public GitHub repository and upload these files, keeping the folders
   (including the hidden `.github` folder).
2. Settings > Pages > Source: **GitHub Actions**.
3. Actions > "Update price signals" > Run workflow.

The API is then at `https://<user>.github.io/<repo>/v1/signal/latest.json`.
It rebuilds about twice an hour; GitHub can delay scheduled runs, and pauses them
in public repositories after 60 days without repository activity.

## Endpoints
| Path | Content |
|---|---|
| `v1/signal/latest.json` | Newest day-ahead trading day: hourly price, rank, band, cheapest 2/3/4 h blocks |
| `v1/signal/YYYY-MM-DD.json` | A given trading day (last 30) |
| `v1/imbalance/latest.json` | Latest half-hour imbalance price, volume, short/long |
| `v1/imbalance/recent.json` | About two days of half-hourly imbalance |
| `v1/history.json` | Daily average, min and max, last 30 days |
| `v1/index.json` | Build time and available days |

Times are UTC. A trading day starts the previous evening.
Devices should check `trading_day` and the hour's `start`/`end`, and fall back to
their own schedule if the data is stale or unavailable.

## Before public launch
Confirm SEMO's terms allow republishing its data.
