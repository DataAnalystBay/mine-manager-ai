import { useEffect, useMemo, useState } from "react";

import { createDelivery, previewDelivery } from "../../api/fuelApi";
import useFuelText from "./useFuelText";

/*
 * Receive a delivery (Target Design M5, and the desktop dialog on
 * board 03). Received litres come from the dips before and after,
 * never from the invoice. Driver and attendant confirm together.
 */

const RECENT_HOURS = 12;

function DeliveryForm({ tanks, initialTankId = null, variant = "desktop", source = "web", onSaved, onCancel }) {
  const { t, n, dateTime, errorText } = useFuelText();
  const phone = variant === "phone";

  const [form, setForm] = useState(() => ({
    tankId: tanks.some((row) => row.id === initialTankId)
      ? String(initialTankId)
      : tanks[0] ? String(tanks[0].id) : "",
    supplier: "",
    reference: "",
    plate: "",
    driver: "",
    invoiced: "",
    useLast: true,
    beforeCm: "",
    afterCm: "",
    temperature: "",
    confirmed: false,
  }));
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(null);
  const [previewState, setPreviewState] = useState({ key: null, result: null, error: null });
  const [openedAt] = useState(() => Date.now());

  const tank = useMemo(() => tanks.find((row) => String(row.id) === form.tankId) || null, [tanks, form.tankId]);
  const lastDip = tank?.last_dip || null;
  const lastDipRecent = Boolean(lastDip) && openedAt - new Date(lastDip.measured_at).getTime() < RECENT_HOURS * 3600 * 1000;
  const usingLast = form.useLast && lastDipRecent;

  const body = useMemo(() => {
    if (!form.tankId || form.afterCm === "" || !(Number(form.invoiced) > 0)) return null;
    if (!usingLast && form.beforeCm === "") return null;
    const request = {
      tank_id: Number(form.tankId),
      after_cm: Number(form.afterCm),
      invoiced_l: Number(form.invoiced),
    };
    if (usingLast) request.before_dip_id = lastDip.id;
    else request.before_cm = Number(form.beforeCm);
    return request;
  }, [form.tankId, form.afterCm, form.invoiced, form.beforeCm, usingLast, lastDip]);

  const key = body ? JSON.stringify(body) : null;

  useEffect(() => {
    if (!key) return undefined;
    let active = true;
    const timer = setTimeout(() => {
      previewDelivery(JSON.parse(key))
        .then((result) => active && setPreviewState({ key, result, error: null }))
        .catch((error) => active && setPreviewState({ key, result: null, error }));
    }, 350);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [key]);

  const current = key !== null && previewState.key === key;
  const preview = current ? previewState.result : null;
  const previewError = current ? previewState.error : null;

  const set = (field) => (event) =>
    setForm({ ...form, [field]: event.target.type === "checkbox" ? event.target.checked : event.target.value });

  const canSave = Boolean(preview && form.supplier.trim() && form.reference.trim() && form.confirmed && !saving);

  const save = async (event) => {
    event.preventDefault();
    if (!canSave) return;
    setSaving(true);
    setSaveError(null);
    try {
      const row = await createDelivery({
        ...body,
        supplier: form.supplier.trim(),
        reference: form.reference.trim(),
        vehicle_plate: form.plate.trim() || null,
        driver_name: form.driver.trim() || null,
        fuel_temperature_c: form.temperature === "" ? null : Number(form.temperature),
        confirmed: form.confirmed,
        source,
      });
      onSaved?.(row);
    } catch (error) {
      setSaveError(errorText(error));
      setSaving(false);
    }
  };

  const input = phone ? "fuel-phone__big-input" : "fuel-input";
  const bigStyle = phone ? { fontSize: 20, minHeight: 52 } : undefined;

  return (
    <form className="fuel-stack" onSubmit={save} style={{ gap: 12 }}>
      <div className="fuel-form-grid">
        <label className="fuel-field">{t("delivery.supplier")}
          <input className="fuel-input" required maxLength={120} value={form.supplier} onChange={set("supplier")} />
        </label>
        <label className="fuel-field">{t("delivery.reference")}
          <input className="fuel-input" required maxLength={120} value={form.reference} onChange={set("reference")} />
        </label>
        <label className="fuel-field">{t("delivery.plate")}
          <input className="fuel-input" maxLength={30} value={form.plate} onChange={set("plate")} />
        </label>
        <label className="fuel-field">{t("delivery.driver")}
          <input className="fuel-input" maxLength={120} value={form.driver} onChange={set("driver")} />
        </label>
        <label className="fuel-field">{t("delivery.invoiced")}
          <input className={input} style={bigStyle} required type="number" inputMode="decimal" min="1" step="0.1" value={form.invoiced} onChange={set("invoiced")} />
        </label>
        <label className="fuel-field">{t("delivery.tank")}
          <select className="fuel-select" value={form.tankId} onChange={set("tankId")}>
            {tanks.map((row) => <option key={row.id} value={row.id}>{row.code}</option>)}
          </select>
        </label>
      </div>

      {lastDipRecent ? (
        <label className="fuel-check">
          <input type="checkbox" checked={form.useLast} onChange={set("useLast")} />
          {t("delivery.useLastDip", { litres: n(lastDip.litres, 0), at: dateTime(lastDip.measured_at) })}
        </label>
      ) : null}

      <div className="fuel-form-grid">
        {!usingLast ? (
          <label className="fuel-field">{t("delivery.before")}
            <input className={input} style={bigStyle} type="number" inputMode="decimal" min="0" step="0.1" value={form.beforeCm} onChange={set("beforeCm")} />
          </label>
        ) : null}
        <label className="fuel-field">{t("delivery.after")}
          <input className={input} style={bigStyle} type="number" inputMode="decimal" min="0" step="0.1" value={form.afterCm} onChange={set("afterCm")} />
        </label>
      </div>

      {previewError ? <div role="alert" className="fuel-alert is-red"><span>{errorText(previewError)}</span></div> : null}

      {preview ? (
        <div className={phone ? "fuel-phone__info" : "fuel-card"} style={{ gap: 6, display: "flex", flexDirection: "column", padding: 14 }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
            <span>{t("delivery.received")}</span><strong>{n(preview.received)} {t("units.l")}</strong>
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
            <span>{t("delivery.invoicedShort")}</span><strong>{n(preview.invoiced)} {t("units.l")}</strong>
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", paddingTop: 6, borderTop: "1px solid #eef2f7" }}>
            <span style={{ fontSize: 13, fontWeight: 800 }}>{t("delivery.difference")}</span>
            <span style={{ fontSize: 20, fontWeight: 900, color: preview.within_tolerance ? "#166534" : "#9a3412" }}>
              {preview.difference > 0 ? "+" : ""}{n(preview.difference)} {t("units.l")} · {preview.difference_pct > 0 ? "+" : ""}{n(preview.difference_pct, 2)}%
            </span>
          </div>
        </div>
      ) : null}

      {preview ? (
        <div role="status" className={`fuel-alert ${preview.within_tolerance ? "is-green" : "is-orange"}`}>
          <span>
            {preview.within_tolerance
              ? t("delivery.withinTolerance", { tol: n(preview.tolerance_pct, 2) })
              : t("delivery.outsideTolerance", { tol: n(preview.tolerance_pct, 2) })}
          </span>
        </div>
      ) : null}

      <label className="fuel-field" style={{ maxWidth: 240 }}>{t("delivery.temperature")}
        <input className="fuel-input" type="number" inputMode="decimal" min="-60" max="80" step="0.1" value={form.temperature} onChange={set("temperature")} />
      </label>

      <label className="fuel-check" style={{ padding: "0 12px", borderRadius: 12, background: "#ffffff", border: "1px solid #e2e8f0" }}>
        <input type="checkbox" checked={form.confirmed} onChange={set("confirmed")} />
        {t("delivery.confirm")}
      </label>

      {saveError ? <div role="alert" className="fuel-alert is-red"><span>{saveError}</span></div> : null}

      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        {onCancel ? <button type="button" className="fuel-btn" onClick={onCancel}>{t("common.cancel")}</button> : null}
        <button type="submit" className={phone ? "fuel-phone__save" : "fuel-btn is-primary"} disabled={!canSave}>
          {saving ? t("common.saving") : t("delivery.save")}
        </button>
      </div>
      <p className="fuel-note" style={{ margin: 0 }}>{t("delivery.note")}</p>
    </form>
  );
}

export default DeliveryForm;
