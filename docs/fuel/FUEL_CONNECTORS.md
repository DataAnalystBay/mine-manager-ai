# Fuel connectors: open data feed and Wialon

Fuel Management can take data from dispensers, tank gauges and telematics. Both connectors are set up in **Fuel Setup → Connectors**, by an Administrator. Mine Managers can see the log of what was received.

Both were built against published formats and tested with mock data. They still need proving against real equipment at the pilot (see section 4).

## 1. Open data feed

Create a key in **Connectors → Open data feed**. The key is shown once; only a hash is stored. Send it in the `X-Fuel-Key` header.

| Endpoint | Fields |
| --- | --- |
| `POST /api/fuel/feed/v1/fills` | `external_id`, `unit`, `tank`, `litres`, `hour_meter` or `odometer`, `time`, optional `attendant`, `note` |
| `POST /api/fuel/feed/v1/tank-levels` | `external_id`, `tank`, `cm` or `litres`, `time` |
| `POST /api/fuel/feed/v1/telematics` | `external_id`, `unit`, one or more of `engine_hours`, `odometer_km`, `fuel_level_l`, `time` |

- **Format:** a JSON list, `{"items": [...]}`, or CSV with the same column names. At most 1,000 items per call.
- **Time:** ISO 8601 (`2026-11-11T08:30:00Z`). Without a zone it is read as site time.
- **Sending again:** an accepted `external_id` is reported as a duplicate and saved once. A rejected one can be sent again, for example after its machine has been added.
- **Fills** go through the same checks as fills typed by people. A fill with no meter reading is flagged "No meter reading".
- **Tank levels** become dips with source `gauge`, at most one per tank per 15 minutes.

```bash
curl -X POST https://app.your-domain.mn/api/fuel/feed/v1/fills \
  -H "X-Fuel-Key: $FUEL_KEY" -H "Content-Type: application/json" \
  -d '[{"external_id":"d-1001","unit":"MT86-01","tank":"Сав-01","litres":320,"hour_meter":12040,"time":"2026-11-11T08:30:00Z"}]'
```

The response lists each item as `accepted`, `duplicate` or `rejected`, with a reason for rejects.

## 2. Wialon server setting

Wialon tokens are stored encrypted with a server key. Without it the connector cannot be saved, and the screen says so.

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Put the result in `FUEL_CONNECTOR_KEY` in the backend environment. Keep it stable: if it changes, each mine's token must be entered again.

Then, in **Connectors → Wialon telematics**, enter the host (for example `https://hst-api.wialon.com`, or your Wialon Local address; it must be `https://`), the token, and how units are matched. Fill in the **Telematics** field on each machine in the equipment registry with its Wialon unit name or ID. **Test connection** shows how many units matched and lists those that did not.

## 3. Run the sync every 15 minutes

Run this next to the email task. A time already stored for a machine is skipped, so repeated runs are safe.

```bash
cd backend
python -m app.scripts.fuel_connectors
```

It exits with a non-zero code if any mine failed. The last sync and last error also show in **Connectors**.

## 4. Check at the pilot

- **Counter units.** Wialon's documentation gives `cneh` in hours and `cnm` in km or miles, but another version of its docs says seconds and metres. The connector reads hours and km, converts miles when the account uses US or imperial units, and treats engine hours above 500,000 as seconds. Compare a few machines with their real meters. Mileage reported in metres would not be caught.
- **Fuel sensor name.** It must match the sensor's name in Wialon.
- **Session limits.** The sync logs in and out on each run. Watch for Wialon's request limit (error 1003) on large fleets.
