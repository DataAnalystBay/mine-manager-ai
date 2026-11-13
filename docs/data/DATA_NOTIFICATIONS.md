# Data Management: late-report emails (Phase 1 v2)

When a report has not arrived by its due time, Data Management emails the
source's owner. One command does it, run **every minute** by the server's
scheduler, the same way as Fuel's `app/scripts/fuel_notifications.py` and
Dispatch's `app/scripts/dispatch_notifications.py`.

## 1. When a report counts as late

Each source has a due time, a due day and an email switch. Mine Managers
and Administrators set them on **Data Management → Sources**.

| Expected | Due | Example (due time 10:00, due day 5) |
| --- | --- | --- |
| Every day | the next day at the due time | 11.11's production report is late from 11.12 10:00 |
| Every month | the due day of the next month, at the due time | October's report is late from 11.05 10:00 |
| When needed | never late | — |

Defaults are 10:00 and the 5th, and the email is on. A source that has
never sent anything is "never", not late: nothing is emailed until its
first report has arrived.

## 2. Who gets the email

The source's **owner**, when the owner is a user of the mine's company
with an email address. An owner typed as a name only (a team, or a person
without an account) receives nothing; the attempt is logged as
**skipped**. Repeats, copying the Mine Manager and in-app notices are
Phase 2.

Each late report is emailed **once**. The next email for that source comes
only when a later report is late too.

## 3. Email settings on the server

The same Microsoft 365 settings as Fuel, Dispatch and the website contact
form (`MS_GRAPH_TENANT_ID`, `MS_GRAPH_CLIENT_ID`, `MS_GRAPH_CLIENT_SECRET`,
`MS_GRAPH_SENDER`), and `APP_BASE_URL` for the "Open Imports" link. Data
Management uses the shared sender `app/services/graph_mail_service.py` as
it is.

Without these settings nothing is sent and the attempt is written to
`data_email_log` as **skipped**, once per late report (not once a minute).
A **failed** send is tried again on the next run.

## 4. Run it every minute

```bash
cd backend
python -m app.scripts.data_notifications            # send what is due
python -m app.scripts.data_notifications --dry-run  # list what is due; changes and sends nothing
```

**Linux (cron):**

```cron
* * * * * cd /srv/mine-manager-ai/backend && ./venv/bin/python -m app.scripts.data_notifications >> /var/log/data_notifications.log 2>&1
```

**Windows (Task Scheduler):** a task that starts every minute, all day
("Repeat task every 1 minute, for a duration of Indefinitely"), running
`backend\venv\Scripts\python.exe -m app.scripts.data_notifications` in the
`backend` folder.

Two runs never overlap: on PostgreSQL a run that starts while another is
still going stops at once.
