import { useEffect, useState } from "react";

import { getEmailLog, getEmailSettings, sendReport, updateEmailSettings } from "../../api/fuelApi";
import { EmailLog } from "./FuelReport";
import useFuelText from "./useFuelText";

/*
 * Fuel Setup → Reports & email (board 12 schedule). Administrators change
 * it; Mine Managers can see it and send themselves a test email.
 */

function EmailSettingsTab({ isAdmin }) {
  const { t, dateTime, errorText } = useFuelText();
  const [form, setForm] = useState(null);
  const [log, setLog] = useState(null);
  const [message, setMessage] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getEmailSettings().then(setForm).catch((err) => setMessage({ kind: "error", text: errorText(err) }));
    getEmailLog().then(setLog).catch(() => setLog([]));
  }, [errorText]);

  if (!form) return message ? <div role="alert" className="fuel-alert is-red"><span>{message.text}</span></div> : <p role="status" className="fuel-note">{t("common.loading")}</p>;

  const set = (key) => (event) => setForm({ ...form, [key]: event.target.type === "checkbox" ? event.target.checked : event.target.value });
  const toggleRole = (role) =>
    setForm({ ...form, email_roles: form.email_roles.includes(role) ? form.email_roles.filter((r) => r !== role) : [...form.email_roles, role] });

  const save = async (event) => {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      setForm(await updateEmailSettings({
        email_morning_enabled: form.email_morning_enabled,
        email_morning_time: form.email_morning_time,
        email_monthly_enabled: form.email_monthly_enabled,
        email_monthly_day: Number(form.email_monthly_day),
        email_alerts_enabled: form.email_alerts_enabled,
        email_roles: form.email_roles,
        report_language: form.report_language,
      }));
      setMessage({ kind: "ok", text: t("mail.saved") });
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setBusy(false);
    }
  };

  const test = async () => {
    setBusy(true);
    setMessage(null);
    try {
      await sendReport("test");
      setMessage({ kind: "ok", text: t("mail.testSent") });
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setBusy(false);
      getEmailLog().then(setLog).catch(() => undefined);
    }
  };

  return (
    <div className="fuel-stack">
      <form className="fuel-card" onSubmit={save} style={{ maxWidth: 720, gap: 12 }}>
        <h2 className="fuel-section-title">{t("mail.title")}</h2>
        {!form.mail_configured ? <div className="fuel-alert is-orange"><span>{t("mail.notConfigured")}</span></div> : null}

        <label className="fuel-check">
          <input type="checkbox" checked={form.email_morning_enabled} onChange={set("email_morning_enabled")} disabled={!isAdmin} />
          {t("mail.morning")}
        </label>
        <label className="fuel-field" style={{ maxWidth: 160 }}>{t("mail.time")}
          <input className="fuel-input" type="time" value={form.email_morning_time} onChange={set("email_morning_time")} disabled={!isAdmin} />
        </label>

        <label className="fuel-check">
          <input type="checkbox" checked={form.email_monthly_enabled} onChange={set("email_monthly_enabled")} disabled={!isAdmin} />
          {t("mail.monthly")}
        </label>
        <label className="fuel-field" style={{ maxWidth: 160 }}>{t("mail.day")}
          <input className="fuel-input" type="number" min="1" max="28" value={form.email_monthly_day} onChange={set("email_monthly_day")} disabled={!isAdmin} />
        </label>

        <label className="fuel-check">
          <input type="checkbox" checked={form.email_alerts_enabled} onChange={set("email_alerts_enabled")} disabled={!isAdmin} />
          {t("mail.alerts")}
        </label>

        <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
          <legend className="fuel-field" style={{ marginBottom: 6 }}>{t("mail.roles")}</legend>
          <div className="fuel-chips">
            {form.role_choices.map((role) => (
              <button key={role} type="button" className="fuel-chip" aria-pressed={form.email_roles.includes(role)} onClick={() => toggleRole(role)} disabled={!isAdmin}>
                {t(`mail.roleNames.${role}`)}
              </button>
            ))}
          </div>
          <div className="fuel-note" style={{ margin: "6px 0 0" }}>{t("mail.recipients", { n: form.recipients })}</div>
        </fieldset>

        <label className="fuel-field" style={{ maxWidth: 200 }}>{t("mail.language")}
          <select className="fuel-select" value={form.report_language} onChange={set("report_language")} disabled={!isAdmin}>
            {["mn", "en"].map((code) => <option key={code} value={code}>{t(`mail.languages.${code}`)}</option>)}
          </select>
        </label>

        <p className="fuel-note" style={{ margin: 0 }}>{t("mail.serverNote")}</p>
        {message ? <div role={message.kind === "error" ? "alert" : "status"} className={`fuel-alert ${message.kind === "error" ? "is-red" : "is-green"}`}><span>{message.text}</span></div> : null}

        <div className="fuel-header__row">
          {isAdmin ? <button type="submit" className="fuel-btn is-primary" disabled={busy}>{busy ? t("common.saving") : t("mail.save")}</button> : null}
          <button type="button" className="fuel-btn" onClick={test} disabled={busy}>{t("mail.test")}</button>
        </div>
      </form>

      <div className="fuel-card" style={{ maxWidth: 720 }}>
        <h3 className="fuel-section-title" style={{ margin: 0, fontSize: 15 }}>{t("rep.logTitle")}</h3>
        <EmailLog rows={log} t={t} dateTime={dateTime} />
      </div>
    </div>
  );
}

export default EmailSettingsTab;
