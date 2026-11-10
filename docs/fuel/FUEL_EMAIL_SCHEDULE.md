# Fuel emails: morning email, monthly PDF and alerts

Fuel Management sends three kinds of email (Target Design board 12):

- **Morning email:** sent on weekdays, after the time set for the site (default 07:30).
- **Monthly PDF report:** sent on the chosen day of the month, for the previous month.
- **Alerts:** sent when a new high-priority case is found. Cases marked restricted are never emailed.

Each mine switches these on in **Fuel Setup → Reports & email**. Recipients are chosen by role there; only active users with an email address receive anything.

## 1. Email settings on the server

Emails go through Microsoft 365, using the same settings as the website contact form:

| Variable | Value |
| --- | --- |
| `MS_GRAPH_TENANT_ID` | Azure AD tenant id |
| `MS_GRAPH_CLIENT_ID` | App registration (client) id, with the `Mail.Send` application permission |
| `MS_GRAPH_CLIENT_SECRET` | Client secret |
| `MS_GRAPH_SENDER` | Mailbox the emails are sent from, e.g. `reports@your-domain.mn` |
| `APP_BASE_URL` | Address of the app used in email links, e.g. `https://app.your-domain.mn` |

If these are missing, nothing is sent. Each attempt shows in the send log as "Not sent", and the in-app preview and PDF download still work.

## 2. Run the sender every 15 minutes

The command sends only what is due, and the send log stops anything going out twice. That makes it safe to run often.

```bash
cd backend
python -m app.scripts.fuel_notifications            # send what is due
python -m app.scripts.fuel_notifications --dry-run  # only list what is due
```

**Linux (cron):**

```cron
*/15 * * * * cd /srv/mine-manager-ai/backend && ./venv/bin/python -m app.scripts.fuel_notifications >> /var/log/fuel_notifications.log 2>&1
```

**Windows (Task Scheduler):**

1. Create a task that runs every 15 minutes, all day.
2. Program: `C:\path\to\mine-manager-ai\backend\venv\Scripts\python.exe`
3. Arguments: `-m app.scripts.fuel_notifications`
4. Start in: `C:\path\to\mine-manager-ai\backend`

The command exits with code 1 if a send failed. A failed send is tried again on the next run.

## 3. Check it

1. In **Fuel Setup → Reports & email**, press **Send a test email to me**.
2. Run the command with `--dry-run` to see what is due right now.
3. The last sends, with their status, are listed on the Monthly report page and in the Setup tab.
