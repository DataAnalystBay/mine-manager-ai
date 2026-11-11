# Mine Dispatch: alerts and emails (Phase D4)

Mine Dispatch checks its alert rules and sends its emails from one command, run **every minute** by the server's scheduler, the same way as Fuel's `app/scripts/fuel_notifications.py` (see `docs/fuel/FUEL_EMAIL_SCHEDULE.md`).

For every mine with Dispatch switched on, each run:

1. **Checks the alert rules** against the records of the shift running now. A condition that starts raises an alert; one that ends clears it. The rules and their thresholds are in **Dispatch Setup → Alert rules**.
2. **Sends the morning email** once it is due: on or after the time in **Dispatch Setup → Shifts → Settings** (default 08:15), once per local day, when it is switched on there. It covers every shift that ended in the 24 hours before that time; a shift whose report is not approved yet is marked "not approved, provisional figures".
3. **Emails new alerts** whose rule has the email channel, to the rule's roles and its extra addresses (D5).

The rules are also checked after every write in the app (a trip, a delay, a truck move, a phone sync, an import) and whenever the alert list on 05 Delays or 07 Shift report is read. So the list on the pages is current even between scheduler runs; the scheduler is what sends email.

## 1. Email settings on the server

The same Microsoft 365 settings as Fuel and the website contact form (`MS_GRAPH_TENANT_ID`, `MS_GRAPH_CLIENT_ID`, `MS_GRAPH_CLIENT_SECRET`, `MS_GRAPH_SENDER`) and `APP_BASE_URL` for the "Open the report" link. Dispatch uses the shared sender `app/services/graph_mail_service.py` as it is.

Without these settings nothing is sent. The attempt is written to the Dispatch send log as **skipped**. A skipped morning email is logged once a day, not once a minute.

Recipients are active users of the mine's company, with an email address, whose role is chosen in Setup: the morning email's roles, or the alert rule's roles. Roles with no app users (maintenance lead, safety officer) receive nothing until such users exist. An alert rule can also list up to 10 **extra email addresses** (Setup → Alert rules, since D5) for people without an account, such as a contractor's supervisor; they are added to the rule's recipients when its Email channel is on.

For the whole pilot set-up (mail, scheduler, users, Setup data, shadow shift) see `DISPATCH_PILOT_CHECKLIST.md`.

## 2. Run it every minute

```bash
cd backend
python -m app.scripts.dispatch_notifications                                  # do what is due
python -m app.scripts.dispatch_notifications --dry-run                        # list what is due; changes and sends nothing
python -m app.scripts.dispatch_notifications --preview-morning morning.html   # write today's morning email; sends nothing
```

**Linux (cron):**

```cron
* * * * * cd /srv/mine-manager-ai/backend && ./venv/bin/python -m app.scripts.dispatch_notifications >> /var/log/dispatch_notifications.log 2>&1
```

**Windows (Task Scheduler):**

1. Create a task that starts every minute, all day ("Repeat task every 1 minute, for a duration of Indefinitely").
2. Program: `C:\path\to\mine-manager-ai\backend\venv\Scripts\python.exe`
3. Arguments: `-m app.scripts.dispatch_notifications`
4. Start in: `C:\path\to\mine-manager-ai\backend`
5. Settings: "If the task is already running: Do not start a new instance".

The command exits with code 1 if an email failed. A failed email is tried again on the next run.

## 3. Missed, late and overlapping runs

| Situation | What happens |
| --- | --- |
| **A run is missed** (server busy, scheduler stopped for a while) | Nothing is lost. Alert durations come from the times in the records (load, delay, assignment and phone times), not from counting runs, so the next run raises or clears exactly what is true then. An alert that started and ended entirely between two runs is not raised; the pages and the shift report still show the underlying delay or gap. |
| **The morning email's minute is missed** | The next run that day sends it (the rule is "on or after the time, not yet sent today"). If the whole day is missed, that day's email is not sent later; the next day's covers its own 24 hours. |
| **Two runs overlap** (a slow run still going when the next starts) | On PostgreSQL the command takes an advisory lock (`pg_try_advisory_lock`) on its own connection. A second run finds it taken, prints "Another run is still going" and exits at once. If the process dies, PostgreSQL drops the lock with its connection. On Windows, also set "Do not start a new instance". |
| **The same email twice** | The send log stops it: a sent (or skipped) morning email is not repeated that day; an alert is emailed once. |
| **An issue that flaps** (clears and comes back) | Each return is a new alert, but it is not emailed again if the same issue was emailed less than **alert repeat minutes** ago (Setup, default 15). Such an alert shows as "suppressed" in the send state. |
| **Mail not configured** | Logged as skipped (once a day for the morning email, once per alert). The in-app previews and the PDF still work. |

## 4. Check it without sending

1. `python -m app.scripts.dispatch_notifications --dry-run` lists, per mine, the alerts that would be raised or cleared and the emails that are due, and changes nothing.
2. `--preview-morning FILE` writes today's morning email to a file.
3. In the app, **07 Shift report → Morning email → Preview today's email** shows the same email, and **Send by email** opens a preview of the report email (with its recipient count) before anything is sent.
4. `GET /api/dispatch/email/log` (Superintendent and above) lists the last attempts and their status.

## 5. Rules in the MVP

| Rule | Raised when | Cleared when |
| --- | --- | --- |
| Excavator without trucks | A planned excavator has had no truck assigned and no load for the set minutes (not while it has an open delay) | A truck is assigned or a load is recorded |
| Too many trucks | The match factor (trucks × load time ÷ reference cycle) has been above the threshold for the set minutes since the last truck move | Trucks are moved away |
| Long queue | About the set number of trucks wait at one excavator (estimated from the match, no GPS) | Fewer trucks wait |
| Open trip | A truck's last load has no dump and no later load for the set minutes (not while it has an open delay) | The truck loads again, or the trip is closed |
| Breakdown not accepted | A breakdown has had no maintenance acknowledgement for the set minutes | Maintenance acknowledges, or the delay ends |
| Long breakdown / long refuelling | The delay has run for the set minutes | The delay ends |
| Checker phone silent | A planned checker's phone has sent nothing for the set minutes (or never this shift) | The phone syncs |
| Low shift forecast | After the first hour, the shift is below the set percent of the plan for the time passed | It catches up |
| Speeding | Needs GPS (Phase 2); never raised before GPS is connected | — |

SMS is not connected in the MVP (decision T11); the SMS channel is shown as "not connected" in Setup.
