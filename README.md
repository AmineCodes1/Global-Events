# Global Events Lakehouse

Apache NiFi project that ingests flights, earthquakes, wildfire detections, and weather into PostgreSQL/PostGIS and an Azure Data Lake Gen2, with Grafana visualization and Telegram alerts.

This repository follows `docs/PROJECT_SPEC.md`.

## Quick start

Follow [`docs/startup-guide.md`](docs/startup-guide.md) for prerequisites,
environment setup, Windows/Linux startup commands, starting live NiFi source
groups, processor/controller-service details, verification, replay, and safe
shutdown. In brief: configure the ignored `docker/.env`, download the JDBC
driver, start the Compose stack, then start the four source groups in NiFi.

Never commit `.env` or real credentials.

## Presentation

Use [`docs/demo-script.md`](docs/demo-script.md) for the architecture overview,
a staged NiFi canvas walkthrough, the 20-minute speaker outline, and guidance
for arranging a crowded process-group canvas without changing its behavior.
For processor-by-processor diagrams of all eight exported groups, see
[`docs/nifi-process-group-schemas.md`](docs/nifi-process-group-schemas.md).
For the separate five-minute local JSON-routing exercise, see
[`docs/nifi-beginner-demo.md`](docs/nifi-beginner-demo.md). It adds only three
bind mounts to the existing Compose configuration; the approved mount change
was applied while preserving NiFi's existing named volumes. Build the new
demonstration process group in the NiFi UI.

## Project status

The local NiFi 2.6.0 stack has four provider flows, compressed bronze archives,
Snappy Parquet silver outputs, gold aggregates, source-success metrics, and
significant-quake weather enrichment. A live run verified fresh bronze,
silver, and gold ADLS writes using the service principal; Grafana showed current
weather, aircraft, earthquakes, and source-health data. FIRMS may return a
valid header-only response when no detections are available. Runtime
processor/group state changes as the UI is operated; use
[`docs/startup-guide.md`](docs/startup-guide.md) for startup and verification.

The alert flow has been tested through its pending/outbox path, but no external
notification was sent. Keep alerts stopped until the Azure Function URL/key
and Function app Telegram settings are deliberately configured. Previously
observed error queues are preserved for inspection. Live process-group exports
are in `nifi/flow-definitions/`.

The database init scripts run only on a fresh Postgres data volume. For schema
changes after first boot, apply SQL migrations manually or recreate the volume
after backing up any data you need. Apply
`docker/postgres/migrations/04_weather_history.sql` before enabling the
Open-Meteo hourly-archive branch on an existing database.

## Azure resources

Follow `docs/azure-setup.md` to choose an allowed region, provision ADLS and
deploy the Function. The Function needs Telegram app settings before it can
deliver notifications. Local tools load `docker/.env` automatically.

For local Function development, start Azurite with
`docker compose --env-file docker/.env -f docker/docker-compose.yml --profile azure-local up -d azurite`,
copy `azure/function_app/local.settings.json.example` to
`azure/function_app/local.settings.json`, then start Functions Core Tools from
`azure/function_app`.

## Verification

Install `requirements-dev.txt`, set `PG_ADMIN_PASSWORD` in `docker/.env`, and
start the Compose stack before running `python -m pytest -q`. The database
integration tests require the PostGIS container. CI provisions PostGIS and
runs the full test suite automatically.

## Data attribution

Attribute OpenSky Network and comply with its research/non-commercial terms;
USGS earthquake feeds are public domain; acknowledge NASA FIRMS/LANCE; and
attribute Open-Meteo under CC BY 4.0. Verify current provider terms before
presenting.

## Troubleshooting

| Symptom | Check |
|---|---|
| NiFi HTTPS warning | The local NiFi container uses a self-signed certificate. |
| Database tests skip | Set `PG_ADMIN_PASSWORD` in `docker/.env` and start Postgres. |
| Replay returns 503 | Record API samples first; OpenSky and FIRMS need credentials. |
| NiFi reports `UnknownHostException` | Follow [`docs/nifi-dns-troubleshooting.md`](docs/nifi-dns-troubleshooting.md) to compare Windows/container DNS and safely decide whether a NiFi-only DNS override is needed. |
| FIRMS request fails | Check `FIRMS_MAP_KEY` in `docker/.env`, ensure `mock-api` is running, and do not put the key in NiFi URLs or logs. |
| Grafana panels show no data | Check `http://localhost:3000/api/datasources/uid/postgres-events/health`; provision the database in both `database` and `jsonData.database`, and use Grafana's `grafana-postgresql-datasource` plugin ID in dashboard references. |
| Grafana basemap says API KEY REQUIRED | The provisioned map uses Grafana's built-in OpenStreetMap layer and needs no key. If switching to CARTO or another keyed provider, configure its key outside dashboard JSON and never commit it. |
| No lake report rows | Confirm Parquet exists under `silver/` and Azure credentials are valid. |
| Telegram alerts fail | Check Function app settings, Function key, and the alert Function deployment. |

## Replay mode

Switch only the NiFi source base-url parameters to the mock endpoints
(`http://mock-api:9000/opensky`, `http://mock-api:9000/usgs`,
`http://mock-api:9000/firms`, and
`http://mock-api:9000/openmeteo/forecast`). The
OpenSky routes replay requests around OAuth; live requests use the configured
OAuth provider.
FIRMS live requests also use this local service at
`http://mock-api:9000/firms-live`; set `FIRMS_MAP_KEY` in `docker/.env` and
never expose it in NiFi properties or logs. The service starts with the normal
Compose stack, so it is available for either live proxying or replay. To enable
replay, set the source URLs above and run:

`docker compose --env-file docker/.env -f docker/docker-compose.yml up -d`
