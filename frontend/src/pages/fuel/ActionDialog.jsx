import { useState } from "react";
import { Dialog, DialogContent, DialogTitle } from "@mui/material";

import { createAction, updateAction } from "../../api/fuelApi";
import useFuelText from "./useFuelText";

/*
 * Create or edit a fuel action (board 06). From a case, the saving type,
 * machine and expected saving are filled in by the server; the owner is a
 * user of the system or a typed name and team.
 */

const TYPED = "typed";

function ActionForm({ initial, anomaly, owners, equipment, onClose, onSaved }) {
  const { t, localInput, errorText } = useFuelText();
  const today = localInput().slice(0, 10);
  const [form, setForm] = useState(() => ({
    title: initial?.title || anomaly?.suggestedTitle || "",
    description: initial?.description || "",
    savings_type: initial?.savings_type || "none",
    equipment_id: initial?.subject_type === "equipment" ? String(initial.subject_id) : "",
    owner: initial?.owner_user_id ? String(initial.owner_user_id) : initial?.owner_name ? TYPED : "",
    owner_name: initial?.owner_user_id ? "" : initial?.owner_name || "",
    owner_team: initial?.owner_team || "",
    due_date: initial?.due_date || "",
    started_on: initial?.started_on || today,
    expected_cost: initial?.expected_cost ?? "",
  }));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });
  const fromCase = Boolean(anomaly && !initial);

  const submit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    const body = {
      title: form.title.trim(),
      description: form.description.trim() || null,
      due_date: form.due_date || null,
      started_on: form.started_on || null,
      owner_team: form.owner_team.trim() || null,
    };
    if (form.owner === TYPED) {
      body.owner_user_id = null;
      body.owner_name = form.owner_name.trim() || null;
    } else if (form.owner) {
      body.owner_user_id = Number(form.owner);
    } else {
      body.owner_user_id = null;
    }
    if (fromCase) {
      body.anomaly_id = anomaly.id;
    } else {
      body.savings_type = form.savings_type;
      if (!initial && form.equipment_id) body.equipment_id = Number(form.equipment_id);
      body.expected_cost = form.expected_cost === "" ? null : Number(form.expected_cost);
    }
    try {
      const row = initial ? await updateAction(initial.id, body) : await createAction(body);
      onSaved(row);
    } catch (err) {
      setError(errorText(err));
      setSaving(false);
    }
  };

  return (
    <form className="fuel-stack" onSubmit={submit} style={{ gap: 12, paddingTop: 4 }}>
      {fromCase ? <div className="fuel-alert is-blue"><span>{t("act.form.sourceCase")}: {anomaly.label}</span></div> : null}
      <label className="fuel-field">{t("act.form.title")}
        <input className="fuel-input" required maxLength={300} value={form.title} onChange={set("title")} />
      </label>
      <label className="fuel-field">{t("act.form.description")}
        <textarea className="fuel-textarea" maxLength={4000} value={form.description} onChange={set("description")} />
      </label>

      {!fromCase ? (
        <div className="fuel-form-grid">
          <label className="fuel-field">{t("act.form.savingsType")}
            <select className="fuel-select" value={form.savings_type} onChange={set("savings_type")}>
              {["fuel_rate", "one_off", "none"].map((type) => <option key={type} value={type}>{t(`act.types.${type}`)}</option>)}
            </select>
          </label>
          {!initial ? (
            <label className="fuel-field">{t("act.form.equipment")}
              <select className="fuel-select" value={form.equipment_id} onChange={set("equipment_id")} required={form.savings_type === "fuel_rate"}>
                <option value="">{t("act.form.noEquipment")}</option>
                {equipment.map((unit) => <option key={unit.id} value={unit.id}>{unit.code}</option>)}
              </select>
            </label>
          ) : null}
          {form.savings_type !== "none" ? (
            <label className="fuel-field">{t("act.form.expected")}
              <input className="fuel-input" type="number" min="0" step="1000" value={form.expected_cost} onChange={set("expected_cost")} />
            </label>
          ) : null}
        </div>
      ) : null}

      <div className="fuel-form-grid">
        <label className="fuel-field">{t("act.form.owner")}
          <select className="fuel-select" value={form.owner} onChange={set("owner")}>
            <option value="">—</option>
            {owners.map((person) => <option key={person.id} value={person.id}>{person.name}</option>)}
            <option value={TYPED}>{t("act.form.ownerTyped")}</option>
          </select>
        </label>
        {form.owner === TYPED ? (
          <label className="fuel-field">{t("act.form.ownerName")}
            <input className="fuel-input" required maxLength={255} value={form.owner_name} onChange={set("owner_name")} />
          </label>
        ) : null}
        <label className="fuel-field">{t("act.form.ownerTeam")}
          <input className="fuel-input" maxLength={120} value={form.owner_team} onChange={set("owner_team")} />
        </label>
        <label className="fuel-field">{t("act.form.started")}
          <input className="fuel-input" type="date" max={today} value={form.started_on} onChange={set("started_on")} />
        </label>
        <label className="fuel-field">{t("act.form.due")}
          <input className="fuel-input" type="date" value={form.due_date} onChange={set("due_date")} />
        </label>
      </div>

      {error ? <div role="alert" className="fuel-alert is-red"><span>{error}</span></div> : null}
      <div style={{ display: "flex", gap: 10, justifyContent: "flex-end" }}>
        <button type="button" className="fuel-btn" onClick={onClose}>{t("common.cancel")}</button>
        <button type="submit" className="fuel-btn is-primary" disabled={saving || !form.title.trim()}>
          {saving ? t("common.saving") : t("act.form.save")}
        </button>
      </div>
    </form>
  );
}

function ActionDialog({ open, initial = null, anomaly = null, owners = [], equipment = [], onClose, onSaved }) {
  const { t } = useFuelText();
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle sx={{ fontWeight: 900 }}>{initial ? t("act.form.editTitle") : t("act.form.createTitle")}</DialogTitle>
      <DialogContent>
        {open ? (
          <ActionForm
            key={initial?.id ?? `new-${anomaly?.id ?? ""}`}
            initial={initial}
            anomaly={anomaly}
            owners={owners}
            equipment={equipment}
            onClose={onClose}
            onSaved={onSaved}
          />
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

export default ActionDialog;
