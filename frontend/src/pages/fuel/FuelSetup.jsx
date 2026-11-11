import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Dialog, DialogActions, DialogContent, DialogTitle } from "@mui/material";

import {
  createEquipment,
  createPrice,
  createTank,
  getBaselines,
  getSettings,
  listEquipment,
  listPlans,
  listPrices,
  listTanks,
  setPlan,
  updateEquipment,
  updateSettings,
  updateTank,
  uploadCalibration,
} from "../../api/fuelApi";
import useAuth from "../../hooks/useAuth";
import { isAdministratorRole, isFuelManager } from "../../utils/fuelRoles";
import ConnectorsTab from "./ConnectorsTab";
import EmailSettingsTab from "./EmailSettingsTab";
import useFuelText from "./useFuelText";
import "./fuel.css";

/* Target Design board 08 — Fuel Setup. Changes are admin-only. */

const TABS = ["equipment", "tanks", "prices", "rules", "email", "connectors", "permissions"];
// Mine Managers and above (connectors: the received-data log; set-up is admin-only).
const MANAGER_TABS = ["email", "connectors"];
const CLASSES = ["haul_truck", "excavator", "loader", "dozer", "light_vehicle", "other"];
const TANK_KINDS = ["storage", "service", "bowser"];
const RULE_FIELDS = [
  ["stock_tolerance_pct", 0.1],
  ["lph_alert_pct", 1],
  ["lph_alert_days", 1],
  ["duplicate_window_min", 1],
  ["late_entry_hours", 1],
  ["savings_min_days_after", 1],
];

const emptyOr = (value) => (value === "" || value === null || value === undefined ? null : Number(value));

function Message({ message }) {
  if (!message) return null;
  return (
    <div role={message.kind === "error" ? "alert" : "status"} className={`fuel-alert ${message.kind === "error" ? "is-red" : "is-green"}`}>
      <span>{message.text}</span>
    </div>
  );
}

/* ---------------- Equipment ---------------- */

function EquipmentDialog({ open, initial, onClose, onSaved }) {
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      {open ? <EquipmentForm key={initial?.id ?? "new"} initial={initial} onClose={onClose} onSaved={onSaved} /> : null}
    </Dialog>
  );
}

function EquipmentForm({ initial, onClose, onSaved }) {
  const { t, errorText } = useFuelText();
  const [form, setForm] = useState(() => ({
    code: initial?.code || "",
    model: initial?.model || "",
    equipment_class: initial?.equipment_class || "haul_truck",
    fuel_tank_l: initial?.fuel_tank_l ?? "",
    usage_meter: initial?.usage_meter || "hours",
    baseline_lph: initial?.baseline_lph ?? "",
    baseline_source: initial?.baseline_source || "manufacturer",
    baseline_reason: "",
    is_active: initial?.is_active ?? true,
  }));
  const baselineChanged = Boolean(initial) && emptyOr(form.baseline_lph) !== (initial.baseline_lph ?? null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const set = (key) => (event) =>
    setForm({ ...form, [key]: event.target.type === "checkbox" ? event.target.checked : event.target.value });

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    const body = {
      code: form.code,
      model: form.model || null,
      equipment_class: form.equipment_class,
      fuel_tank_l: emptyOr(form.fuel_tank_l),
      usage_meter: form.usage_meter,
      baseline_lph: emptyOr(form.baseline_lph),
      baseline_source: form.baseline_lph === "" ? null : form.baseline_source,
    };
    try {
      if (initial) {
        await updateEquipment(initial.id, {
          ...body,
          is_active: form.is_active,
          ...(baselineChanged ? { baseline_reason: form.baseline_reason } : {}),
        });
      } else {
        await createEquipment(body);
      }
      onSaved();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  return (
      <form onSubmit={save}>
        <DialogTitle sx={{ fontWeight: 900 }}>{initial ? t("setup.editEquipment") : t("setup.addEquipment")}</DialogTitle>
        <DialogContent>
          <div className="fuel-form-grid" style={{ paddingTop: 4 }}>
            <label className="fuel-field">{t("setup.fields.code")}
              <input className="fuel-input" required maxLength={50} value={form.code} onChange={set("code")} placeholder="MT86-01" />
            </label>
            <label className="fuel-field">{t("setup.fields.model")}
              <input className="fuel-input" maxLength={120} value={form.model} onChange={set("model")} />
            </label>
            <label className="fuel-field">{t("setup.fields.class")}
              <select className="fuel-select" value={form.equipment_class} onChange={set("equipment_class")}>
                {CLASSES.map((c) => <option key={c} value={c}>{t(`classes.${c}`)}</option>)}
              </select>
            </label>
            <label className="fuel-field">{t("setup.fields.fuelTank")}
              <input className="fuel-input" type="number" min="1" step="0.1" value={form.fuel_tank_l} onChange={set("fuel_tank_l")} />
            </label>
            <label className="fuel-field">{t("setup.fields.meter")}
              <select className="fuel-select" value={form.usage_meter} onChange={set("usage_meter")}>
                <option value="hours">{t("setup.meters.hours")}</option>
                <option value="km">{t("setup.meters.km")}</option>
              </select>
            </label>
            <label className="fuel-field">
              {t("setup.fields.baseline")} ({form.usage_meter === "km" ? t("units.l100") : t("units.lph")})
              <input className="fuel-input" type="number" min="0.1" step="0.1" value={form.baseline_lph} onChange={set("baseline_lph")} />
            </label>
            <label className="fuel-field">{t("setup.fields.baselineSource")}
              <select className="fuel-select" value={form.baseline_source} onChange={set("baseline_source")} disabled={form.baseline_lph === ""}>
                {["manufacturer", "history", "manual"].map((s) => <option key={s} value={s}>{t(`setup.baselineSources.${s}`)}</option>)}
              </select>
            </label>
            {baselineChanged ? (
              <label className="fuel-field" style={{ gridColumn: "1 / -1" }}>{t("baseline.reason")}
                <input className="fuel-input" required minLength={3} maxLength={500} value={form.baseline_reason} onChange={set("baseline_reason")} />
                <span className="fuel-note" style={{ margin: 0, fontWeight: 600 }}>{t("baseline.reasonHint")}</span>
              </label>
            ) : null}
            {initial ? (
              <label className="fuel-check">
                <input type="checkbox" checked={form.is_active} onChange={set("is_active")} />
                {t("setup.fields.active")}
              </label>
            ) : null}
          </div>
          {error ? <div role="alert" className="fuel-alert is-red" style={{ marginTop: 12 }}>{error}</div> : null}
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <button type="button" className="fuel-btn" onClick={onClose}>{t("common.cancel")}</button>
          <button type="submit" className="fuel-btn is-primary" disabled={saving}>{saving ? t("common.saving") : t("common.save")}</button>
        </DialogActions>
      </form>
  );
}

function EquipmentTab({ isAdmin }) {
  const { t, n, errorText } = useFuelText();
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [dialog, setDialog] = useState({ open: false, initial: null });
  const [baselines, setBaselines] = useState(null);

  const load = useCallback(() => {
    listEquipment().then(setRows).catch((err) => setError(errorText(err)));
    getBaselines().then(setBaselines).catch(() => setBaselines(null));
  }, [errorText]);

  const unitBaseline = (id) => baselines?.units?.find((u) => u.equipment_id === id) || null;

  useEffect(() => { load(); }, [load]);

  return (
    <div className="fuel-stack">
      <div className="fuel-alert is-blue"><span>{t("setup.registryNote")}</span></div>
      <div className="fuel-header">
        <h2 className="fuel-section-title">{t("setup.tabs.equipment")}{rows ? ` · ${rows.length}` : ""}</h2>
        {isAdmin ? (
          <button type="button" className="fuel-btn is-primary" onClick={() => setDialog({ open: true, initial: null })}>
            {t("setup.addEquipment")}
          </button>
        ) : null}
      </div>
      {error ? <div role="alert" className="fuel-alert is-red">{error}</div> : null}
      {baselines && Object.keys(baselines.classes || {}).length ? (
        <div className="fuel-card" style={{ gap: 8 }}>
          <h3 className="fuel-section-title" style={{ margin: 0, fontSize: 15 }}>{t("baseline.classTitle")}</h3>
          <div className="fuel-header__row" style={{ gap: 8 }}>
            {Object.entries(baselines.classes).map(([cls, info]) => (
              <span key={cls} className="fuel-pill is-gray">
                {t(`classes.${cls}`)}: {info.value !== null ? `${n(info.value, 1)} ${t("units.lph")}` : t("baseline.notEnough", { n: info.rates, min: baselines.min_rates })}
              </span>
            ))}
          </div>
          <p className="fuel-note" style={{ margin: 0 }}>{t("baseline.classNote")}</p>
        </div>
      ) : null}
      {rows && rows.length === 0 ? <div className="fuel-empty">{t("setup.equipmentEmpty")}</div> : null}
      {rows && rows.length > 0 ? (
        <div className="fuel-table-wrap">
          <table className="fuel-table">
            <thead>
              <tr>
                <th>{t("setup.fields.code")}</th>
                <th>{t("setup.fields.model")}</th>
                <th>{t("setup.fields.class")}</th>
                <th className="is-num">{t("setup.fields.fuelTank")}</th>
                <th className="is-num">{t("setup.fields.baseline")}</th>
                <th>{t("setup.fields.meter")}</th>
                <th>{t("setup.fields.telematics")}</th>
                <th>{t("setup.fields.active")}</th>
                {isAdmin ? <th><span className="fuel-visually-hidden">{t("common.edit")}</span></th> : null}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td><strong>{row.code}</strong></td>
                  <td>{row.model || "—"}</td>
                  <td>{t(`classes.${row.equipment_class}`)}</td>
                  <td className="is-num">{row.fuel_tank_l ? `${n(row.fuel_tank_l)} ${t("units.l")}` : "—"}</td>
                  <td className="is-num">
                    {row.baseline_lph
                      ? `${n(row.baseline_lph)} ${row.usage_meter === "km" ? t("units.l100") : t("units.lph")}`
                      : unitBaseline(row.id)?.baseline
                        ? <span title={t("cons.sources_baseline.history")}>{n(unitBaseline(row.id).baseline, 1)} {t("units.lph")} <span className="fuel-row-sub">{t("cons.sources_baseline.history")}</span></span>
                        : "—"}
                  </td>
                  <td>{t(`setup.meters.${row.usage_meter}`)}</td>
                  <td>{row.telematics_ref || t("setup.notConnected")}</td>
                  <td>{row.is_active ? t("common.yes") : t("common.no")}</td>
                  {isAdmin ? (
                    <td>
                      <button type="button" className="fuel-btn is-small is-link" onClick={() => setDialog({ open: true, initial: row })}>
                        {t("common.edit")}
                      </button>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <EquipmentDialog
        open={dialog.open}
        initial={dialog.initial}
        onClose={() => setDialog({ open: false, initial: null })}
        onSaved={() => { setDialog({ open: false, initial: null }); load(); }}
      />
    </div>
  );
}

/* ---------------- Tanks ---------------- */

function TankDialog({ open, initial, onClose, onSaved }) {
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      {open ? <TankForm key={initial?.id ?? "new"} initial={initial} onClose={onClose} onSaved={onSaved} /> : null}
    </Dialog>
  );
}

function TankForm({ initial, onClose, onSaved }) {
  const { t, errorText } = useFuelText();
  const [form, setForm] = useState(() => ({
    code: initial?.code || "",
    name: initial?.name || "",
    kind: initial?.kind || "storage",
    capacity_l: initial?.capacity_l ?? "",
    is_active: initial?.is_active ?? true,
  }));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const set = (key) => (event) =>
    setForm({ ...form, [key]: event.target.type === "checkbox" ? event.target.checked : event.target.value });

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (initial) {
        await updateTank(initial.id, { name: form.name || null, kind: form.kind, capacity_l: Number(form.capacity_l), is_active: form.is_active });
      } else {
        await createTank({ code: form.code, name: form.name || null, kind: form.kind, capacity_l: Number(form.capacity_l) });
      }
      onSaved();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  return (
      <form onSubmit={save}>
        <DialogTitle sx={{ fontWeight: 900 }}>{initial ? t("setup.editTank") : t("setup.addTank")}</DialogTitle>
        <DialogContent>
          <div className="fuel-form-grid" style={{ paddingTop: 4 }}>
            <label className="fuel-field">{t("setup.fields.tankCode")}
              <input className="fuel-input" required maxLength={50} value={form.code} onChange={set("code")} disabled={Boolean(initial)} placeholder="Сав-01" />
            </label>
            <label className="fuel-field">{t("setup.fields.tankName")}
              <input className="fuel-input" maxLength={120} value={form.name} onChange={set("name")} />
            </label>
            <label className="fuel-field">{t("setup.fields.kind")}
              <select className="fuel-select" value={form.kind} onChange={set("kind")}>
                {TANK_KINDS.map((k) => <option key={k} value={k}>{t(`tankKinds.${k}`)}</option>)}
              </select>
            </label>
            <label className="fuel-field">{t("setup.fields.capacity")}
              <input className="fuel-input" required type="number" min="1" step="0.1" value={form.capacity_l} onChange={set("capacity_l")} />
            </label>
            {initial ? (
              <label className="fuel-check">
                <input type="checkbox" checked={form.is_active} onChange={set("is_active")} />
                {t("setup.fields.active")}
              </label>
            ) : null}
          </div>
          {error ? <div role="alert" className="fuel-alert is-red" style={{ marginTop: 12 }}>{error}</div> : null}
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <button type="button" className="fuel-btn" onClick={onClose}>{t("common.cancel")}</button>
          <button type="submit" className="fuel-btn is-primary" disabled={saving}>{saving ? t("common.saving") : t("common.save")}</button>
        </DialogActions>
      </form>
  );
}

function TanksTab({ isAdmin }) {
  const { t, n, dateTime, errorText } = useFuelText();
  const [rows, setRows] = useState(null);
  const [message, setMessage] = useState(null);
  const [dialog, setDialog] = useState({ open: false, initial: null });
  const fileInput = useRef(null);
  const uploadFor = useRef(null);

  const load = useCallback(() => {
    listTanks().then(setRows).catch((err) => setMessage({ kind: "error", text: errorText(err) }));
  }, [errorText]);

  useEffect(() => { load(); }, [load]);

  const pickChart = (tank) => {
    uploadFor.current = tank;
    fileInput.current?.click();
  };

  const onFile = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    const tank = uploadFor.current;
    if (!file || !tank) return;
    try {
      const chart = await uploadCalibration(tank.id, file);
      setMessage({ kind: "ok", text: t("setup.chartUploaded", { version: chart.version, tank: tank.code }) });
      load();
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    }
  };

  return (
    <div className="fuel-stack">
      <div className="fuel-header">
        <h2 className="fuel-section-title">{t("setup.tabs.tanks")}{rows ? ` · ${rows.length}` : ""}</h2>
        {isAdmin ? (
          <button type="button" className="fuel-btn is-primary" onClick={() => setDialog({ open: true, initial: null })}>
            {t("setup.addTank")}
          </button>
        ) : null}
      </div>
      <p className="fuel-note" style={{ margin: 0 }}>{t("setup.chartHelp")}</p>
      <Message message={message} />
      <input ref={fileInput} type="file" accept=".csv,text/csv,text/plain" hidden onChange={onFile} />
      {rows && rows.length === 0 ? <div className="fuel-empty">{t("setup.tanksEmpty")}</div> : null}
      {rows && rows.length > 0 ? (
        <div className="fuel-table-wrap">
          <table className="fuel-table">
            <thead>
              <tr>
                <th>{t("setup.fields.tankCode")}</th>
                <th>{t("setup.fields.kind")}</th>
                <th className="is-num">{t("setup.fields.capacity")}</th>
                <th>{t("setup.fields.chart")}</th>
                <th>{t("setup.fields.lastDip")}</th>
                <th>{t("setup.fields.active")}</th>
                {isAdmin ? <th><span className="fuel-visually-hidden">{t("common.edit")}</span></th> : null}
              </tr>
            </thead>
            <tbody>
              {rows.map((tank) => (
                <tr key={tank.id}>
                  <td><strong>{tank.code}</strong>{tank.name ? <span className="fuel-row-sub">{tank.name}</span> : null}</td>
                  <td>{t(`tankKinds.${tank.kind}`)}</td>
                  <td className="is-num">{n(tank.capacity_l, 0)} {t("units.l")}</td>
                  <td>
                    {tank.chart_version
                      ? <span className="fuel-pill is-green">{t("setup.chartVersion", { version: tank.chart_version, points: tank.chart_points })}</span>
                      : <span className="fuel-pill is-orange">{t("setup.noChart")}</span>}
                  </td>
                  <td>
                    {tank.last_dip
                      ? <>{n(tank.last_dip.litres, 0)} {t("units.l")}<span className="fuel-row-sub">{dateTime(tank.last_dip.measured_at)}</span></>
                      : "—"}
                  </td>
                  <td>{tank.is_active ? t("common.yes") : t("common.no")}</td>
                  {isAdmin ? (
                    <td style={{ whiteSpace: "nowrap" }}>
                      <button type="button" className="fuel-btn is-small" onClick={() => pickChart(tank)}>
                        {tank.chart_version ? t("setup.replaceChart") : t("setup.uploadChart")}
                      </button>{" "}
                      <button type="button" className="fuel-btn is-small is-link" onClick={() => setDialog({ open: true, initial: tank })}>
                        {t("common.edit")}
                      </button>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <TankDialog
        open={dialog.open}
        initial={dialog.initial}
        onClose={() => setDialog({ open: false, initial: null })}
        onSaved={() => { setDialog({ open: false, initial: null }); load(); }}
      />
    </div>
  );
}

/* ---------------- Prices ---------------- */

function PricesTab({ isAdmin }) {
  const { t, n, day, errorText } = useFuelText();
  const [rows, setRows] = useState(null);
  const [form, setForm] = useState({ price_per_l: "", effective_from: new Date().toISOString().slice(0, 10) });
  const [message, setMessage] = useState(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => {
    listPrices().then(setRows).catch((err) => setMessage({ kind: "error", text: errorText(err) }));
  }, [errorText]);

  useEffect(() => { load(); }, [load]);

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      await createPrice({ fuel_type: "diesel", price_per_l: Number(form.price_per_l), effective_from: form.effective_from });
      setForm({ ...form, price_per_l: "" });
      load();
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setSaving(false);
    }
  };

  const current = rows?.find((row) => row.effective_from <= new Date().toISOString().slice(0, 10));

  return (
    <div className="fuel-grid">
      <div className="fuel-card">
        <h2 className="fuel-section-title">{t("setup.tabs.prices")}</h2>
        {current ? (
          <div>
            <div className="fuel-card-label">{t("setup.currentPrice")}</div>
            <div className="fuel-big-number">₮{n(current.price_per_l, 2)} / {t("units.l")}</div>
            <div className="fuel-note">{day(current.effective_from)}</div>
          </div>
        ) : null}
        {rows && rows.length === 0 ? <div className="fuel-empty">{t("setup.pricesEmpty")}</div> : null}
        {rows && rows.length > 0 ? (
          <table className="fuel-table" style={{ minWidth: 0 }}>
            <thead>
              <tr>
                <th>{t("setup.fields.effectiveFrom")}</th>
                <th className="is-num">{t("setup.fields.price")}</th>
                <th>{t("setup.fields.enteredBy")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td>{day(row.effective_from)}</td>
                  <td className="is-num">₮{n(row.price_per_l, 2)}</td>
                  <td>{row.created_by_name || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
        <p className="fuel-note" style={{ margin: 0 }}>{t("setup.priceNote")}</p>
      </div>
      {isAdmin ? (
        <form className="fuel-card" onSubmit={save}>
          <h2 className="fuel-section-title">{t("setup.addPrice")}</h2>
          <label className="fuel-field">{t("setup.fields.price")}
            <input className="fuel-input" required type="number" min="1" step="0.01" value={form.price_per_l} onChange={(e) => setForm({ ...form, price_per_l: e.target.value })} />
          </label>
          <label className="fuel-field">{t("setup.fields.effectiveFrom")}
            <input className="fuel-input" required type="date" value={form.effective_from} onChange={(e) => setForm({ ...form, effective_from: e.target.value })} />
          </label>
          <Message message={message} />
          <div><button type="submit" className="fuel-btn is-primary" disabled={saving}>{saving ? t("common.saving") : t("common.save")}</button></div>
        </form>
      ) : null}
    </div>
  );
}

/* ---------------- Rules ---------------- */

function RulesTab({ isAdmin }) {
  const { t, errorText } = useFuelText();
  const [form, setForm] = useState(null);
  const [message, setMessage] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getSettings().then(setForm).catch((err) => setMessage({ kind: "error", text: errorText(err) }));
  }, [errorText]);

  if (!form) return <Message message={message} />;

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    const body = { operator_pin_required: Boolean(form.operator_pin_required) };
    RULE_FIELDS.forEach(([key]) => { body[key] = Number(form[key]); });
    try {
      setForm(await updateSettings(body));
      setMessage({ kind: "ok", text: t("setup.rulesSaved") });
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fuel-stack">
    <form className="fuel-card" onSubmit={save} style={{ maxWidth: 720 }}>
      <h2 className="fuel-section-title">{t("setup.tabs.rules")}</h2>
      <div className="fuel-form-grid">
        {RULE_FIELDS.map(([key, step]) => (
          <label key={key} className="fuel-field">{t(`setup.rules.${key}`)}
            <input
              className="fuel-input"
              type="number"
              min={step}
              step={step}
              value={form[key]}
              disabled={!isAdmin}
              onChange={(e) => setForm({ ...form, [key]: e.target.value })}
            />
          </label>
        ))}
      </div>
      <label className="fuel-check">
        <input
          type="checkbox"
          checked={Boolean(form.operator_pin_required)}
          disabled={!isAdmin}
          onChange={(e) => setForm({ ...form, operator_pin_required: e.target.checked })}
        />
        {t("setup.rules.operator_pin_required")}
      </label>
      <p className="fuel-note" style={{ margin: 0 }}>{t("setup.rulesNote")}</p>
      <Message message={message} />
      {isAdmin ? (
        <div><button type="submit" className="fuel-btn is-primary" disabled={saving}>{saving ? t("common.saving") : t("common.save")}</button></div>
      ) : null}
    </form>
    <PlanCard isAdmin={isAdmin} />
    <PlanningCard isAdmin={isAdmin} />
    </div>
  );
}

function PlanningCard({ isAdmin }) {
  const { t, errorText } = useFuelText();
  const [form, setForm] = useState(null);
  const [message, setMessage] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getSettings()
      .then((row) => setForm({
        safety_stock_l: row.safety_stock_l ?? "",
        supplier_lead_days: row.supplier_lead_days ?? 2,
        order_size_l: row.order_size_l ?? 18000,
        default_supplier: row.default_supplier || "",
      }))
      .catch((err) => setMessage({ kind: "error", text: errorText(err) }));
  }, [errorText]);

  if (!form) return <Message message={message} />;
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      await updateSettings({
        safety_stock_l: form.safety_stock_l === "" ? null : Number(form.safety_stock_l),
        supplier_lead_days: Number(form.supplier_lead_days),
        order_size_l: Number(form.order_size_l),
        default_supplier: form.default_supplier.trim() || null,
      });
      setMessage({ kind: "ok", text: t("pl.card.saved") });
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <form className="fuel-card" onSubmit={save} style={{ maxWidth: 720 }}>
      <h2 className="fuel-section-title">{t("pl.card.title")}</h2>
      <div className="fuel-form-grid">
        <label className="fuel-field">{t("pl.card.safety")}
          <input className="fuel-input" type="number" min="0" step="any" value={form.safety_stock_l} onChange={set("safety_stock_l")} disabled={!isAdmin} />
        </label>
        <label className="fuel-field">{t("pl.card.lead")}
          <input className="fuel-input" type="number" min="0" max="60" step="1" required value={form.supplier_lead_days} onChange={set("supplier_lead_days")} disabled={!isAdmin} />
        </label>
        <label className="fuel-field">{t("pl.card.orderSize")}
          <input className="fuel-input" type="number" min="1" step="any" required value={form.order_size_l} onChange={set("order_size_l")} disabled={!isAdmin} />
        </label>
        <label className="fuel-field">{t("pl.card.supplier")}
          <input className="fuel-input" maxLength={120} value={form.default_supplier} onChange={set("default_supplier")} disabled={!isAdmin} />
        </label>
      </div>
      <Message message={message} />
      {isAdmin ? <div><button type="submit" className="fuel-btn is-primary" disabled={saving}>{saving ? t("common.saving") : t("pl.card.save")}</button></div> : null}
    </form>
  );
}

function PlanCard({ isAdmin }) {
  const { t, n, localInput, errorText } = useFuelText();
  const [plans, setPlans] = useState(null);
  const [month, setMonth] = useState(() => localInput().slice(0, 7));
  const [litres, setLitres] = useState("");
  const [message, setMessage] = useState(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => {
    listPlans().then(setPlans).catch(() => setPlans([]));
  }, []);

  useEffect(() => { load(); }, [load]);

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      await setPlan(month, Number(litres));
      setMessage({ kind: "ok", text: t("plan.saved", { month }) });
      setLitres("");
      load();
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    } finally {
      setSaving(false);
    }
  };

  const remove = async (planMonth) => {
    setMessage(null);
    try {
      await setPlan(planMonth, null);
      load();
    } catch (err) {
      setMessage({ kind: "error", text: errorText(err) });
    }
  };

  return (
    <div className="fuel-card" style={{ maxWidth: 720 }}>
      <h2 className="fuel-section-title">{t("plan.title")}</h2>
      <p className="fuel-note" style={{ margin: 0 }}>{t("plan.note")}</p>
      {isAdmin ? (
        <form className="fuel-form-grid" onSubmit={save} style={{ alignItems: "end" }}>
          <label className="fuel-field">{t("plan.month")}
            <input className="fuel-input" type="month" required value={month} onChange={(e) => setMonth(e.target.value)} />
          </label>
          <label className="fuel-field">{t("plan.litres")}
            <input className="fuel-input" type="number" required min="1" step="1" value={litres} onChange={(e) => setLitres(e.target.value)} />
          </label>
          <div><button type="submit" className="fuel-btn is-primary" disabled={saving}>{saving ? t("common.saving") : t("plan.save")}</button></div>
        </form>
      ) : null}
      <Message message={message} />
      {plans && plans.length === 0 ? <div className="fuel-empty">{t("plan.none")}</div> : null}
      {plans && plans.length > 0 ? (
        <table className="fuel-table" style={{ minWidth: 0 }}>
          <thead>
            <tr>
              <th>{t("plan.cols.month")}</th>
              <th className="is-num">{t("plan.cols.litres")}</th>
              <th>{t("plan.cols.by")}</th>
              {isAdmin ? <th /> : null}
            </tr>
          </thead>
          <tbody>
            {plans.map((plan) => (
              <tr key={plan.month}>
                <td>{plan.month}</td>
                <td className="is-num">{n(plan.litres, 0)}</td>
                <td>{plan.set_by_name || "—"}</td>
                {isAdmin ? (
                  <td><button type="button" className="fuel-btn is-small is-link" onClick={() => remove(plan.month)}>{t("plan.remove")}</button></td>
                ) : null}
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </div>
  );
}

/* ---------------- Permissions ---------------- */

function PermissionsTab() {
  const { t } = useFuelText();
  const rows = [
    ["record", "recordRoles"],
    ["correct", "correctRoles"],
    ["setup", "setupRoles"],
  ];
  return (
    <div className="fuel-grid">
      <div className="fuel-card">
        <h2 className="fuel-section-title">{t("setup.tabs.permissions")}</h2>
        <table className="fuel-table" style={{ minWidth: 0 }}>
          <thead><tr><th>{t("setup.permissions.action")}</th><th>{t("setup.permissions.roles")}</th></tr></thead>
          <tbody>
            {rows.map(([action, roles]) => (
              <tr key={action}><td>{t(`setup.permissions.${action}`)}</td><td>{t(`setup.permissions.${roles}`)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/* ---------------- Page ---------------- */

function FuelSetup() {
  const { t } = useFuelText();
  const { user } = useAuth();
  const isAdmin = isAdministratorRole(user?.role);
  const [params, setParams] = useSearchParams();
  // Reports & email is for Mine Managers and above.
  const tabs = TABS.filter((key) => !MANAGER_TABS.includes(key) || isFuelManager(user?.role));
  const tab = tabs.includes(params.get("tab")) ? params.get("tab") : "equipment";

  return (
    <div className="fuel-page">
      <header className="fuel-header">
        <div className="fuel-header__titles">
          <div className="fuel-header__row">
            <h1 className="fuel-title">{t("setup.title")}</h1>
            <span className="fuel-pill is-gray">{t("setup.badge")}</span>
          </div>
          <p className="fuel-subtitle">{t("setup.subtitle")}</p>
        </div>
      </header>

      {!isAdmin ? <div className="fuel-alert is-blue"><span>{t("setup.readOnly")}</span></div> : null}

      <div className="fuel-tabs" role="tablist" aria-label={t("setup.title")}>
        {tabs.map((key) => (
          <button
            key={key}
            type="button"
            role="tab"
            id={`fuel-setup-tab-${key}`}
            aria-selected={tab === key}
            aria-controls="fuel-setup-panel"
            className="fuel-tab"
            onClick={() => setParams({ tab: key }, { replace: true })}
          >
            {t(`setup.tabs.${key}`)}
          </button>
        ))}
      </div>

      <section id="fuel-setup-panel" role="tabpanel" aria-labelledby={`fuel-setup-tab-${tab}`}>
        {tab === "equipment" ? <EquipmentTab isAdmin={isAdmin} /> : null}
        {tab === "tanks" ? <TanksTab isAdmin={isAdmin} /> : null}
        {tab === "prices" ? <PricesTab isAdmin={isAdmin} /> : null}
        {tab === "rules" ? <RulesTab isAdmin={isAdmin} /> : null}
        {tab === "email" ? <EmailSettingsTab isAdmin={isAdmin} /> : null}
        {tab === "connectors" ? <ConnectorsTab isAdmin={isAdmin} /> : null}
        {tab === "permissions" ? <PermissionsTab /> : null}
      </section>
    </div>
  );
}

export default FuelSetup;
