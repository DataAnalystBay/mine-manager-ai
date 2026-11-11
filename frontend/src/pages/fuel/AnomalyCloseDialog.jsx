import { useState } from "react";
import { Dialog, DialogContent, DialogTitle } from "@mui/material";

import { closeAnomaly } from "../../api/fuelApi";
import useAuth from "../../hooks/useAuth";
import { anomalyTitle } from "./anomalyText";
import useFuelText from "./useFuelText";

/*
 * Target Design board 11 — close an investigation.
 * A reason is required; "explained" needs at least one record or a
 * note as evidence; "dismissed" needs a note. Closing never edits a
 * fill, dip or stock figure.
 */

function recordLabel(record, t, n, dateTime) {
  if (record.type === "dip") {
    return `${dateTime(record.at)} · ${record.tank_code} · ${n(record.litres, 0)} ${t("units.l")}${record.measured_by_name ? ` · ${record.measured_by_name}` : ""}`;
  }
  const who = record.code || record.supplier || record.tank_code;
  return `${dateTime(record.at)} · ${t(`txTypes.${record.txn_type}`)} · ${who} · ${n(record.litres, 0)} ${t("units.l")}`;
}

function CloseForm({ anomaly, kind, canRestrict, onCancel, onClosed }) {
  const { t, n, day, dateTime, errorText } = useFuelText();
  const { user } = useAuth();
  const reasons = kind === "explained" ? anomaly.explanation.close_reasons : anomaly.explanation.dismiss_reasons;
  const [reason, setReason] = useState("");
  const [refs, setRefs] = useState([]);
  const [note, setNote] = useState("");
  const [visibility, setVisibility] = useState(anomaly.visibility || "team");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const toggle = (record) => {
    const key = `${record.type}:${record.id}`;
    setRefs(refs.includes(key) ? refs.filter((r) => r !== key) : [...refs, key]);
  };

  const noteOk = note.trim().length >= 5;
  const canSave = Boolean(reason) && (kind === "explained" ? refs.length > 0 || noteOk : noteOk) && !saving;

  const submit = async (event) => {
    event.preventDefault();
    if (!canSave) return;
    setSaving(true);
    setError(null);
    try {
      const updated = await closeAnomaly(anomaly.id, {
        kind,
        reason,
        note: note.trim() || null,
        evidence_refs: refs.map((key) => {
          const [type, id] = key.split(":");
          return { type, id: Number(id) };
        }),
        visibility,
      });
      onClosed(updated);
    } catch (err) {
      setError(errorText(err));
      setSaving(false);
    }
  };

  return (
    <form className="fuel-stack" onSubmit={submit} style={{ gap: 14 }}>
      <div className="fuel-note" style={{ margin: 0 }}>{anomalyTitle(anomaly, t, n, day)}</div>

      <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="fuel-field" style={{ marginBottom: 8 }}>
          {t("anom.close.reason")} <span className="fuel-row-sub">· {t("anom.close.required")}</span>
        </legend>
        <div className="fuel-choice" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))" }}>
          {reasons.map((code) => (
            <button key={code} type="button" aria-pressed={reason === code} onClick={() => setReason(code)}>
              {t(`anom.reasons.${code}`)}
            </button>
          ))}
        </div>
      </fieldset>

      {kind === "explained" ? (
        <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
          <legend className="fuel-field" style={{ marginBottom: 8 }}>
            {t("anom.close.evidence")} <span className="fuel-row-sub">· {t("anom.close.atLeastOne")}</span>
          </legend>
          {anomaly.records.length === 0 ? (
            <div className="fuel-note" style={{ margin: 0 }}>{t("anom.close.noRecords")}</div>
          ) : (
            <div className="fuel-stack" style={{ gap: 6, maxHeight: 220, overflowY: "auto" }}>
              {anomaly.records.map((record) => (
                <label key={`${record.type}:${record.id}`} className="fuel-check" style={{ minHeight: 40 }}>
                  <input type="checkbox" checked={refs.includes(`${record.type}:${record.id}`)} onChange={() => toggle(record)} />
                  <span style={{ fontSize: 13 }}>{recordLabel(record, t, n, dateTime)}</span>
                </label>
              ))}
            </div>
          )}
          <div className="fuel-note" style={{ margin: "6px 0 0" }}>{t("anom.close.attachLater")}</div>
        </fieldset>
      ) : null}

      <label className="fuel-field">{t("anom.close.note")}{kind === "dismissed" ? <span className="fuel-row-sub"> · {t("anom.close.required")}</span> : null}
        <textarea className="fuel-textarea" value={note} onChange={(e) => setNote(e.target.value)} placeholder={t("anom.close.notePlaceholder")} maxLength={4000} />
      </label>

      <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
        <legend className="fuel-field" style={{ marginBottom: 8 }}>{t("anom.close.visibility")}</legend>
        <div className="fuel-choice" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))" }}>
          <button type="button" aria-pressed={visibility === "team"} onClick={() => setVisibility("team")}>{t("anom.close.team")}</button>
          <button type="button" aria-pressed={visibility === "restricted"} onClick={() => setVisibility("restricted")} disabled={!canRestrict}>
            {t("anom.close.restricted")}
          </button>
        </div>
        <div className="fuel-note" style={{ margin: "6px 0 0" }}>{t("anom.close.restrictedHint")}</div>
      </fieldset>

      <div className="fuel-alert is-blue"><span>{t("anom.close.auditNote")}</span></div>
      {error ? <div role="alert" className="fuel-alert is-red"><span>{error}</span></div> : null}

      <div className="fuel-header__row" style={{ justifyContent: "space-between" }}>
        <span className="fuel-note">{t("anom.close.closer", { name: user?.full_name || "" })}</span>
        <span style={{ display: "flex", gap: 10 }}>
          <button type="button" className="fuel-btn" onClick={onCancel}>{t("common.cancel")}</button>
          <button type="submit" className="fuel-btn is-primary" disabled={!canSave}>
            {saving ? t("common.saving") : kind === "explained" ? t("anom.close.submitExplained") : t("anom.close.submitDismissed")}
          </button>
        </span>
      </div>
    </form>
  );
}

function AnomalyCloseDialog({ anomaly, kind, canRestrict, onCancel, onClosed }) {
  const { t, n, day } = useFuelText();
  const open = Boolean(anomaly && kind);
  return (
    <Dialog open={open} onClose={onCancel} fullWidth maxWidth="sm">
      <DialogTitle sx={{ fontWeight: 900 }}>
        {open ? t(kind === "explained" ? "anom.close.titleExplained" : "anom.close.titleDismissed", { title: anomalyTitle(anomaly, t, n, day) }) : ""}
      </DialogTitle>
      <DialogContent>
        {open ? (
          <CloseForm key={`${anomaly.id}:${kind}`} anomaly={anomaly} kind={kind} canRestrict={canRestrict} onCancel={onCancel} onClosed={onClosed} />
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

export default AnomalyCloseDialog;
