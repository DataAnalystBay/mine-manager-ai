import { useState } from "react";

import {
  createCrew,
  createShiftPattern,
  listCrews,
  listShiftPatterns,
  updateCrew,
  updateSettings,
  updateShiftPattern,
} from "../../../api/dispatchApi";
import { Check, CmdButton, DetailPanel, Field } from "../components/ui";
import useDispatchText from "../useDispatchText";
import { ALERT_PEOPLE, REPORT_APPROVERS, hhmm, toInput, toNumber, useLoad } from "./helpers";

/* 08 Setup · Shifts, crews and the shift rules (settings). */

function PatternForm({ row, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [form, setForm] = useState({
    code: row?.code || "",
    name: row?.name || "",
    name_en: row?.name_en || "",
    start_time: hhmm(row?.start_time) || "08:00",
    end_time: hhmm(row?.end_time) || "20:00",
    sort: toInput(row?.sort ?? 0),
    is_active: row ? row.is_active : true,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));

  const save = async () => {
    setSaving(true);
    setError(null);
    const body = {
      name: form.name,
      name_en: form.name_en.trim() || null,
      start_time: form.start_time,
      end_time: form.end_time,
      sort: toNumber(form.sort) ?? 0,
    };
    try {
      if (row) {
        await updateShiftPattern(row.id, { ...body, is_active: form.is_active });
      } else {
        await createShiftPattern({ ...body, code: form.code });
      }
      onSaved();
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={row ? d("shifts.editTitle", { name: row.name }) : d("shifts.addTitle")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("common.save")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      {!row ? (
        <Field label={d("shifts.code")}>
          {(props) => (
            <input {...props} className="dp-input" required maxLength={30} value={form.code}
              onChange={(event) => set("code")(event.target.value)} />
          )}
        </Field>
      ) : null}
      <div className="dp-row">
        <Field label={d("shifts.name")}>
          {(props) => (
            <input {...props} className="dp-input" required maxLength={120} value={form.name}
              onChange={(event) => set("name")(event.target.value)} />
          )}
        </Field>
        <Field label={d("shifts.nameEn")}>
          {(props) => (
            <input {...props} className="dp-input" maxLength={120} value={form.name_en}
              onChange={(event) => set("name_en")(event.target.value)} />
          )}
        </Field>
      </div>
      <div className="dp-row">
        <Field label={d("shifts.start")}>
          {(props) => (
            <input {...props} className="dp-input" type="time" required value={form.start_time}
              onChange={(event) => set("start_time")(event.target.value)} />
          )}
        </Field>
        <Field label={d("shifts.end")} hint={form.end_time <= form.start_time ? d("shifts.overnight") : undefined}>
          {(props) => (
            <input {...props} className="dp-input" type="time" required value={form.end_time}
              onChange={(event) => set("end_time")(event.target.value)} />
          )}
        </Field>
        <Field label={d("shifts.sort")}>
          {(props) => (
            <input {...props} className="dp-input" type="number" min="0" max="100" value={form.sort}
              onChange={(event) => set("sort")(event.target.value)} />
          )}
        </Field>
      </div>
      {row ? <Check label={d("common.active")} checked={form.is_active} onChange={set("is_active")} /> : null}
    </DetailPanel>
  );
}

function CrewForm({ row, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [form, setForm] = useState({ code: row?.code || "", name: row?.name || "", is_active: row ? row.is_active : true });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      if (row) {
        await updateCrew(row.id, { name: form.name, is_active: form.is_active });
      } else {
        await createCrew({ code: form.code, name: form.name });
      }
      onSaved();
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  return (
    <DetailPanel
      title={row ? d("crews.editTitle", { name: row.name }) : d("crews.addTitle")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("common.save")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      {!row ? (
        <Field label={d("crews.code")}>
          {(props) => (
            <input {...props} className="dp-input" required maxLength={30} value={form.code}
              onChange={(event) => set("code")(event.target.value)} />
          )}
        </Field>
      ) : null}
      <Field label={d("crews.name")}>
        {(props) => (
          <input {...props} className="dp-input" required maxLength={120} value={form.name}
            onChange={(event) => set("name")(event.target.value)} />
        )}
      </Field>
      {row ? <Check label={d("common.active")} checked={form.is_active} onChange={set("is_active")} /> : null}
    </DetailPanel>
  );
}

function SettingsForm({ settings, onCancel, onSaved }) {
  const { d, errorText } = useDispatchText();
  const [form, setForm] = useState({
    report_approval_minutes: toInput(settings.report_approval_minutes),
    report_approver_roles: settings.report_approver_roles || REPORT_APPROVERS,
    morning_email_enabled: settings.morning_email_enabled,
    morning_email_time: settings.morning_email_time,
    morning_email_roles: settings.morning_email_roles || [],
    checker_undo_minutes: toInput(settings.checker_undo_minutes),
    min_load_interval_min: toInput(settings.min_load_interval_min),
    radio_match_window_min: toInput(settings.radio_match_window_min),
    alert_repeat_minutes: toInput(settings.alert_repeat_minutes),
    crew_rotation_days: toInput(settings.crew_rotation_days),
    timezone: settings.timezone,
    report_language: settings.report_language,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (value) => setForm((previous) => ({ ...previous, [key]: value }));
  const toggleApprover = (role) => (on) =>
    set("report_approver_roles")(on ? [...form.report_approver_roles, role] : form.report_approver_roles.filter((r) => r !== role));
  const toggleRole = (role) => (on) =>
    set("morning_email_roles")(on ? [...form.morning_email_roles, role] : form.morning_email_roles.filter((r) => r !== role));

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await updateSettings({
        report_approval_minutes: toNumber(form.report_approval_minutes),
        report_approver_roles: form.report_approver_roles,
        morning_email_enabled: form.morning_email_enabled,
        morning_email_time: form.morning_email_time,
        morning_email_roles: form.morning_email_roles,
        checker_undo_minutes: toNumber(form.checker_undo_minutes),
        min_load_interval_min: toNumber(form.min_load_interval_min),
        radio_match_window_min: toNumber(form.radio_match_window_min),
        alert_repeat_minutes: toNumber(form.alert_repeat_minutes),
        crew_rotation_days: toNumber(form.crew_rotation_days),
        timezone: form.timezone,
        report_language: form.report_language,
      });
      onSaved();
    } catch (failure) {
      setError(errorText(failure));
      setSaving(false);
    }
  };

  const numberField = (key, label, attrs) => (
    <Field label={label}>
      {(props) => (
        <input {...props} className="dp-input" type="number" required value={form[key]}
          onChange={(event) => set(key)(event.target.value)} {...attrs} />
      )}
    </Field>
  );

  return (
    <DetailPanel
      title={d("settings.editTitle")}
      onSave={save}
      onCancel={onCancel}
      saving={saving}
      error={error}
      saveLabel={d("common.save")}
      cancelLabel={d("common.cancel")}
      closeLabel={d("common.close")}
    >
      {numberField("report_approval_minutes", d("settings.reportApprovalMinutes"), { min: 5, max: 720 })}
      <fieldset className="dp-field" style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="dp-field__label">{d("settings.approverRoles")}</legend>
        <div className="dp-checks">
          {REPORT_APPROVERS.map((role) => (
            <Check key={role} label={d(`settings.approvers.${role}`)} checked={form.report_approver_roles.includes(role)}
              onChange={toggleApprover(role)} />
          ))}
        </div>
        <span className="dp-field__hint">{d("settings.approverHint")}</span>
      </fieldset>
      <Check label={d("settings.morningEmailEnabled")} checked={form.morning_email_enabled} onChange={set("morning_email_enabled")} />
      <Field label={d("settings.morningEmailTime")}>
        {(props) => (
          <input {...props} className="dp-input" type="time" required value={form.morning_email_time}
            onChange={(event) => set("morning_email_time")(event.target.value)} />
        )}
      </Field>
      <fieldset className="dp-field" style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="dp-field__label">{d("settings.morningEmailRoles")}</legend>
        <div className="dp-checks">
          {ALERT_PEOPLE.filter((role) => role !== "maintenance lead").map((role) => (
            <Check key={role} label={d(`alerts.people.${role}`)} checked={form.morning_email_roles.includes(role)}
              onChange={toggleRole(role)} />
          ))}
        </div>
      </fieldset>
      <div className="dp-row">
        {numberField("checker_undo_minutes", d("settings.undoMinutes"), { min: 0, max: 30 })}
        {numberField("min_load_interval_min", d("settings.duplicateMinutes"), { min: 0.1, max: 60, step: 0.1 })}
      </div>
      <div className="dp-row">
        {numberField("radio_match_window_min", d("settings.radioMinutes"), { min: 1, max: 60 })}
        {numberField("alert_repeat_minutes", d("settings.repeatMinutes"), { min: 1, max: 240 })}
      </div>
      <div className="dp-row">
        {numberField("crew_rotation_days", d("settings.rotationDays"), { min: 1, max: 60 })}
        <Field label={d("settings.language")}>
          {(props) => (
            <select {...props} className="dp-select" value={form.report_language}
              onChange={(event) => set("report_language")(event.target.value)}>
              <option value="mn">{d("settings.languages.mn")}</option>
              <option value="en">{d("settings.languages.en")}</option>
            </select>
          )}
        </Field>
      </div>
      <Field label={d("settings.timezone")}>
        {(props) => (
          <input {...props} className="dp-input" required maxLength={50} value={form.timezone}
            onChange={(event) => set("timezone")(event.target.value)} />
        )}
      </Field>
    </DetailPanel>
  );
}

export default function ShiftsTab({ reloadKey, isAdmin, panel, setPanel, onSaved, side, settings }) {
  const { d, number } = useDispatchText();
  const patterns = useLoad(listShiftPatterns, reloadKey);
  const crews = useLoad(listCrews, reloadKey);
  const patternRows = patterns.data || [];
  const crewRows = crews.data || [];
  const people = (settings?.morning_email_roles || []).map((role) => d(`alerts.people.${role}`)).join(", ");

  const open = (type, row) => {
    if (isAdmin) setPanel({ type, row });
  };

  return (
    <div className="dp-split">
      <div className="dp-split__main" role="tabpanel" id="dp-tabpanel-shifts" aria-labelledby="dp-tab-shifts">
        <section className="dp-card">
          <div className="dp-card__head">
            <h2 className="dp-h2">{d("shifts.title")}</h2>
            {isAdmin ? (
              <CmdButton variant="outline" onClick={() => setPanel({ type: "pattern", row: null })}>
                {d("shifts.add")}
              </CmdButton>
            ) : null}
          </div>
          {patterns.loaded && !patternRows.length ? <div className="dp-empty">{d("shifts.empty")}</div> : null}
          <div className="dp-tiles">
            {patternRows.map((pattern) => (
              <button
                key={pattern.id}
                type="button"
                className="dp-tile"
                aria-pressed={panel?.type === "pattern" && panel.row?.id === pattern.id}
                onClick={() => open("pattern", pattern)}
                disabled={!isAdmin}
              >
                <strong>{pattern.name}</strong>
                <span className="dp-muted">
                  {hhmm(pattern.start_time)}–{hhmm(pattern.end_time)} · {d("shifts.length", { hours: number(pattern.minutes / 60, 1) })}
                  {pattern.crosses_midnight ? ` · ${d("shifts.overnight")}` : ""}
                  {!pattern.is_active ? ` · ${d("common.inactive")}` : ""}
                </span>
              </button>
            ))}
          </div>
        </section>

        <section className="dp-card">
          <div className="dp-card__head">
            <h2 className="dp-h2">{d("crews.title")}</h2>
            {settings ? <span className="dp-muted">{d("crews.rotation", { days: settings.crew_rotation_days })}</span> : null}
          </div>
          {crews.loaded && !crewRows.length ? <div className="dp-empty">{d("crews.empty")}</div> : null}
          <div className="dp-tiles">
            {crewRows.map((crew) => (
              <button
                key={crew.id}
                type="button"
                className="dp-tile"
                aria-pressed={panel?.type === "crew" && panel.row?.id === crew.id}
                onClick={() => open("crew", crew)}
                disabled={!isAdmin}
              >
                <strong>{crew.name}</strong>
                <span className="dp-muted">{crew.code}{!crew.is_active ? ` · ${d("common.inactive")}` : ""}</span>
              </button>
            ))}
          </div>
        </section>

        {settings ? (
          <section className="dp-card">
            <div className="dp-card__head">
              <h2 className="dp-h2">{d("settings.title")}</h2>
              {isAdmin ? (
                <CmdButton variant="outline" onClick={() => setPanel({ type: "settings" })}>
                  {d("settings.edit")}
                </CmdButton>
              ) : null}
            </div>
            <div className="dp-card__body">
              <dl className="dp-kv">
                <dt>{d("settings.reportApproval")}</dt>
                <dd>
                  {d("settings.reportApproversValue", {
                    roles: (settings.report_approver_roles || REPORT_APPROVERS).map((r) => d(`settings.approvers.${r}`)).join(", "),
                    minutes: settings.report_approval_minutes,
                  })}
                </dd>
                <dt>{d("settings.morningEmail")}</dt>
                <dd>
                  {settings.morning_email_enabled
                    ? d("settings.morningEmailValue", { time: settings.morning_email_time, roles: people || d("common.none") })
                    : `${d("settings.morningEmailOff")} · ${settings.morning_email_time}`}
                </dd>
                <dt>{d("settings.undo")}</dt>
                <dd>{d("settings.undoValue", { minutes: settings.checker_undo_minutes })}</dd>
                <dt>{d("settings.duplicate")}</dt>
                <dd>{d("settings.duplicateValue", { minutes: number(settings.min_load_interval_min, 1) })}</dd>
                <dt>{d("settings.radio")}</dt>
                <dd>{d("settings.radioValue", { minutes: settings.radio_match_window_min })}</dd>
                <dt>{d("settings.repeat")}</dt>
                <dd>{d("settings.repeatValue", { minutes: settings.alert_repeat_minutes })}</dd>
                <dt>{d("settings.timezone")}</dt>
                <dd>{settings.timezone}</dd>
              </dl>
            </div>
          </section>
        ) : null}
      </div>
      <div className="dp-split__side">
        {panel?.type === "pattern" ? (
          <PatternForm key={panel.row?.id || "new"} row={panel.row} onCancel={() => setPanel(null)} onSaved={onSaved} />
        ) : panel?.type === "crew" ? (
          <CrewForm key={panel.row?.id || "new"} row={panel.row} onCancel={() => setPanel(null)} onSaved={onSaved} />
        ) : panel?.type === "settings" && settings ? (
          <SettingsForm settings={settings} onCancel={() => setPanel(null)} onSaved={onSaved} />
        ) : (
          side
        )}
      </div>
    </div>
  );
}
