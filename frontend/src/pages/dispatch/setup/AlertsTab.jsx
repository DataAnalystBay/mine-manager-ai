import { useState } from "react";

import { listAlertRules, updateAlertRule } from "../../../api/dispatchApi";
import { Check, Chip, DetailPanel, Field, MessageBar } from "../components/ui";
import useDispatchText from "../useDispatchText";
import { ALERT_CHANNELS, ALERT_PEOPLE, ALERT_SEVERITIES, SEVERITY_TONE, useLoad } from "./helpers";

/*
 * 08 Setup · Alert rules: thresholds, severity, people and channels.
 * Extra email addresses (D5-2) reach people without a user account,
 * such as a contractor's supervisor; the server checks and lowercases
 * them (at most 10).
 */

// One address per line, or separated by commas or spaces.
const splitEmails = (text) =>
  String(text || "")
    .split(/[\s,;]+/)
    .map((x) => x.trim())
    .filter(Boolean);

function RuleForm({ rule, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [form, setForm] = useState({
    params: Object.fromEntries(Object.entries(rule.params).map(([key, value]) => [key, String(value)])),
    severity: rule.severity,
    recipient_roles: rule.recipient_roles,
    channels: rule.channels,
    is_active: rule.is_active,
    emails: (rule.recipient_emails || []).join("\n"),
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));
  const toggle = (key, value) => (on) =>
    set(key)(on ? [...form[key], value] : form[key].filter((x) => x !== value));

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await updateAlertRule(rule.rule_key, {
        params: Object.fromEntries(Object.entries(form.params).map(([key, value]) => [key, Number(value)])),
        severity: form.severity,
        recipient_roles: form.recipient_roles,
        channels: form.channels,
        is_active: form.is_active,
        recipient_emails: splitEmails(form.emails),
      });
      onSaved();
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={d("alerts.editTitle", { name: d(`alerts.names.${rule.rule_key}`) })}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("common.save")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      {rule.requires === "gps" ? <MessageBar tone="warning">{d("alerts.needsGps")}</MessageBar> : null}
      <fieldset className="dp-field" style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="dp-field__label">{d("alerts.thresholds")}</legend>
        <div className="dp-row">
          {Object.keys(form.params).map((key) => (
            <Field key={key} label={d(`alerts.params.${key}`)}>
              {(props) => (
                <input {...props} className="dp-input" type="number" required min="0.01" step="any" value={form.params[key]}
                  onChange={(event) => set("params")({ ...form.params, [key]: event.target.value })} />
              )}
            </Field>
          ))}
        </div>
      </fieldset>
      <Field label={d("alerts.severity")}>
        {(props) => (
          <select {...props} className="dp-select" value={form.severity} onChange={(event) => set("severity")(event.target.value)}>
            {ALERT_SEVERITIES.map((key) => <option key={key} value={key}>{d(`alerts.severities.${key}`)}</option>)}
          </select>
        )}
      </Field>
      <fieldset className="dp-field" style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="dp-field__label">{d("alerts.recipients")}</legend>
        <div className="dp-checks">
          {ALERT_PEOPLE.map((role) => (
            <Check key={role} label={d(`alerts.people.${role}`)} checked={form.recipient_roles.includes(role)}
              onChange={toggle("recipient_roles", role)} />
          ))}
        </div>
      </fieldset>
      <Field label={d("alerts.extraEmails")} hint={d("alerts.extraEmailsHint")}>
        {(props) => (
          <textarea {...props} className="dp-textarea" rows={3} value={form.emails} spellCheck={false}
            autoComplete="off" onChange={(event) => set("emails")(event.target.value)} />
        )}
      </Field>
      <fieldset className="dp-field" style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="dp-field__label">{d("alerts.channels")}</legend>
        <div className="dp-checks">
          {ALERT_CHANNELS.map((channel) => (
            <Check key={channel} label={d(`alerts.channelNames.${channel}`)} checked={form.channels.includes(channel)}
              onChange={toggle("channels", channel)} />
          ))}
        </div>
        {form.channels.includes("sms") ? (
          <span className="dp-field__hint">{d("alerts.notConnected", { channel: d("alerts.channelNames.sms") })}</span>
        ) : null}
      </fieldset>
      <Check label={d("alerts.active")} checked={form.is_active} onChange={set("is_active")} />
    </DetailPanel>
  );
}

export default function AlertsTab({ reloadKey, isAdmin, panel, setPanel, onSaved, side, settings }) {
  const { d } = useDispatchText();
  const { data, loaded } = useLoad(listAlertRules, reloadKey);
  const rules = data || [];
  const open = (rule) => {
    if (isAdmin) setPanel({ type: "rule", row: rule });
  };

  return (
    <div className="dp-split">
      <div className="dp-split__main" role="tabpanel" id="dp-tabpanel-alerts" aria-labelledby="dp-tab-alerts">
        <MessageBar>
          {d("alerts.intro", { minutes: settings?.alert_repeat_minutes ?? 15 })} {d("alerts.rulesAreFixed")}
        </MessageBar>
        <section className="dp-card">
          {loaded && !rules.length ? <div className="dp-empty">{d("setup.defaultsMissing")}</div> : null}
          {rules.length ? (
            <div className="dp-table-wrap">
              <table className="dp-table" style={{ minWidth: 820 }}>
                <thead>
                  <tr>
                    <th scope="col">{d("alerts.rule")}</th>
                    <th scope="col">{d("alerts.condition")}</th>
                    <th scope="col">{d("alerts.severity")}</th>
                    <th scope="col">{d("alerts.recipients")}</th>
                    <th scope="col">{d("alerts.channels")}</th>
                    <th scope="col">{d("alerts.active")}</th>
                  </tr>
                </thead>
                <tbody>
                  {rules.map((rule) => (
                    <tr
                      key={rule.rule_key}
                      className={isAdmin ? "is-selectable" : undefined}
                      aria-selected={panel?.type === "rule" && panel.row?.rule_key === rule.rule_key}
                      onClick={() => open(rule)}
                    >
                      <td>
                        {isAdmin ? (
                          <button type="button" className="dp-row-button" onClick={(event) => { event.stopPropagation(); open(rule); }}>
                            {d(`alerts.names.${rule.rule_key}`)}
                          </button>
                        ) : (
                          <strong>{d(`alerts.names.${rule.rule_key}`)}</strong>
                        )}
                      </td>
                      <td>{d(`alerts.conditions.${rule.rule_key}`, rule.params)}</td>
                      <td><Chip tone={SEVERITY_TONE[rule.severity]}>{d(`alerts.severities.${rule.severity}`)}</Chip></td>
                      <td>
                        {rule.recipient_roles.map((role) => d(`alerts.people.${role}`)).join(", ")}
                        {rule.recipient_emails?.length ? (
                          <div className="dp-muted">{d("alerts.extraCount", { n: rule.recipient_emails.length })}</div>
                        ) : null}
                      </td>
                      <td>
                        {rule.channels.map((channel) => d(`alerts.channelNames.${channel}`)).join(", ")}
                        {rule.unavailable_channels.map((channel) => (
                          <div key={channel} className="dp-muted">
                            {d("alerts.notConnected", { channel: d(`alerts.channelNames.${channel}`) })}
                          </div>
                        ))}
                        {rule.requires === "gps" ? <div className="dp-muted">{d("alerts.needsGps")}</div> : null}
                      </td>
                      <td>
                        <Chip tone={rule.is_active ? "ok" : undefined}>{rule.is_active ? d("common.yes") : d("common.no")}</Chip>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </section>
      </div>
      <div className="dp-split__side">
        {panel?.type === "rule" ? (
          <RuleForm key={panel.row.rule_key} rule={panel.row} onCancel={() => setPanel(null)} onSaved={onSaved} />
        ) : (
          side
        )}
      </div>
    </div>
  );
}
