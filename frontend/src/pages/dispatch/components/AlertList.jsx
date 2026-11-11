import { useCallback, useEffect, useState } from "react";

import { acknowledgeAlert, listAlerts } from "../../../api/dispatchApi";
import useDispatchText from "../useDispatchText";
import { hm } from "../siteTime";
import { Chip } from "./ui";

/*
 * The alert list on 05 and 07: open alerts of a shift, most severe
 * first. Reading the list re-checks the rules on the server. Board and
 * sound are what this list shows; email goes out from the scheduler.
 */

const SEVERITY_TONE = { critical: "bad", warning: "warn", info: "info", watch: undefined };
const REFRESH_MS = 60000;

function alertText(d, alert) {
  const p = alert.payload || {};
  const key = alert.rule_key === "checker_silent" && p.never_seen ? "checker_never_seen" : alert.rule_key;
  return d(`alertsList.text.${key}`, {
    label: alert.subject_label || "",
    minutes: p.minutes,
    limit: p.limit,
    trucks: p.trucks ?? p.trucks_waiting,
    mf: p.match_factor,
    percent: p.percent,
  });
}

export default function AlertList({ shiftId, zone, canAck, reloadKey = 0, title }) {
  const { d, errorText } = useDispatchText();
  const [state, setState] = useState({ rows: [], loaded: false, error: null });
  const [tick, setTick] = useState(0);
  const [busy, setBusy] = useState(null);

  const load = useCallback(() => {
    if (!shiftId) return Promise.resolve([]);
    return listAlerts({ shift_id: shiftId, status: "open" });
  }, [shiftId]);

  useEffect(() => {
    let alive = true;
    load()
      .then((rows) => alive && setState({ rows, loaded: true, error: null }))
      .catch((error) => alive && setState((previous) => ({ ...previous, loaded: true, error })));
    return () => {
      alive = false;
    };
  }, [load, reloadKey, tick]);

  useEffect(() => {
    const timer = setInterval(() => setTick((value) => value + 1), REFRESH_MS);
    return () => clearInterval(timer);
  }, []);

  const ack = async (alert) => {
    setBusy(alert.id);
    try {
      await acknowledgeAlert(alert.id);
      setTick((value) => value + 1);
    } catch (failure) {
      setState((previous) => ({ ...previous, error: failure }));
    } finally {
      setBusy(null);
    }
  };

  const rows = state.rows;
  return (
    <section className="dp-card" aria-live="polite">
      <div className="dp-card__head">
        <h2 className="dp-h2">{title || d("alertsList.title")}</h2>
        <span className="dp-muted">{d("alertsList.count", { n: rows.filter((r) => r.status === "active").length })}</span>
      </div>
      {state.error ? <div className="dp-card__body dp-muted">{errorText(state.error)}</div> : null}
      {state.loaded && !rows.length ? <div className="dp-empty">{d("alertsList.none")}</div> : null}
      {rows.length ? (
        <ul className="dp-sources">
          {rows.map((alert) => (
            <li key={alert.id}>
              <div>
                <Chip tone={SEVERITY_TONE[alert.severity]}>{d(`alerts.severities.${alert.severity}`)}</Chip>{" "}
                <strong>{d(`alerts.names.${alert.rule_key}`)}</strong>
                <div>{alertText(d, alert)}</div>
                <div className="dp-muted">
                  {d("alertsList.since", { time: hm(alert.raised_at, zone) })}
                  {alert.status === "acknowledged"
                    ? ` · ${d("alertsList.acked", { name: alert.acknowledged_by_name || "", time: hm(alert.acknowledged_at, zone) })}`
                    : ""}
                  {alert.notify_status === "sent" ? ` · ${d("alertsList.emailed")}` : ""}
                  {alert.payload?.estimated ? ` · ${d("alertsList.estimated")}` : ""}
                </div>
              </div>
              {canAck && alert.status === "active" ? (
                <button type="button" className="dp-btn dp-btn--outline" disabled={busy === alert.id} onClick={() => ack(alert)}>
                  {d("alertsList.ack")}
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      <div className="dp-card__note">{d("alertsList.note")}</div>
    </section>
  );
}
