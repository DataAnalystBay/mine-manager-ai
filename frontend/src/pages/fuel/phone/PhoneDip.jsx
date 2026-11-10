import { useEffect, useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";

import { createDip, listTanks, previewDip } from "../../../api/fuelApi";
import useAuth from "../../../hooks/useAuth";
import useFuelText from "../useFuelText";
import PhoneHeader from "./PhoneHeader";

/*
 * Target Design M4 — tank dip. The chart turns cm into litres;
 * inventory is stored apart from dispensing.
 */

function PhoneDip() {
  const { t, n, dateTime, errorText } = useFuelText();
  const { online } = useOutletContext();
  const { user } = useAuth();

  const [tanks, setTanks] = useState([]);
  const [loadError, setLoadError] = useState(null);
  const [tankId, setTankId] = useState("");
  const [dipCm, setDipCm] = useState("");
  const [water, setWater] = useState(false);
  const [previewState, setPreviewState] = useState({ key: null, result: null, error: null });
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(null);
  const [saved, setSaved] = useState(null);

  useEffect(() => {
    listTanks({ active_only: true })
      .then((rows) => {
        setTanks(rows);
        if (rows[0]) setTankId(String(rows[0].id));
      })
      .catch(setLoadError);
  }, []);

  const tank = useMemo(() => tanks.find((row) => String(row.id) === tankId) || null, [tanks, tankId]);

  const previewKey = tankId && dipCm !== "" && Number(dipCm) >= 0 ? `${tankId}:${dipCm}` : null;

  useEffect(() => {
    if (!previewKey) return undefined;

    let active = true;
    const [tankPart, cmPart] = previewKey.split(":");
    const timer = setTimeout(() => {
      previewDip({ tank_id: Number(tankPart), dip_cm: Number(cmPart) })
        .then((result) => active && setPreviewState({ key: previewKey, result, error: null }))
        .catch((error) => active && setPreviewState({ key: previewKey, result: null, error }));
    }, 300);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [previewKey]);

  const previewCurrent = previewKey !== null && previewState.key === previewKey;
  const preview = previewCurrent ? previewState.result : null;
  const previewError = previewCurrent ? previewState.error : null;

  const previous = preview?.previous || tank?.last_dip || null;
  const change = preview && previous ? preview.litres - previous.litres : null;
  const bigChange = change !== null && tank && Math.abs(change) > Number(tank.capacity_l) * 0.05;

  const save = async (event) => {
    event.preventDefault();
    if (!online || !preview) return;
    setSaving(true);
    setSaveError(null);
    try {
      const dip = await createDip({ tank_id: Number(tankId), dip_cm: Number(dipCm), water_found: water, source: "phone" });
      setSaved(t("phone.dipSaved", { litres: n(dip.litres, 0) }));
      setTanks((rows) => rows.map((row) => (row.id === dip.tank_id ? { ...row, last_dip: dip } : row)));
      setDipCm("");
      setWater(false);
    } catch (err) {
      setSaveError(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <PhoneHeader title={t("phone.dipTitle")} sub={user?.full_name || ""} online={online} />
      <form className="fuel-phone__body" onSubmit={save}>
        {loadError ? <div role="alert" className="fuel-alert is-red"><span>{errorText(loadError)}</span></div> : null}
        {saved ? <div role="status" className="fuel-toast">{saved}</div> : null}

        <div className="fuel-stack" style={{ gap: 6 }}>
          <span className="fuel-phone__label" id="fuel-dip-tank">{t("fill.tank")}</span>
          <div className="fuel-choice" role="radiogroup" aria-labelledby="fuel-dip-tank">
            {tanks.map((row) => (
              <button
                key={row.id}
                type="button"
                role="radio"
                aria-checked={String(row.id) === tankId}
                onClick={() => {
                  setTankId(String(row.id));
                  setSaved(null);
                }}
              >
                {row.code}
              </button>
            ))}
          </div>
          {tank ? (
            <div className="fuel-phone__info">
              <strong style={{ color: "#0f172a" }}>
                {tank.code} · {t(`tankKinds.${tank.kind}`)} · {n(tank.capacity_l, 0)} {t("units.l")}
              </strong>
              <br />
              {tank.chart_version ? t("phone.chartVersion", { version: tank.chart_version }) : t("setup.noChart")}
              {tank.last_dip ? <> · {t("phone.previousDip", { at: dateTime(tank.last_dip.measured_at), litres: n(tank.last_dip.litres, 0) })}</> : null}
            </div>
          ) : null}
        </div>

        <label className="fuel-field">{t("phone.dipReading")}
          <input
            className="fuel-phone__big-input"
            style={{ fontSize: 30, minHeight: 64 }}
            type="number"
            inputMode="decimal"
            min="0"
            step="0.1"
            value={dipCm}
            onChange={(event) => {
              setDipCm(event.target.value);
              setSaved(null);
            }}
          />
        </label>

        {preview ? (
          <div className="fuel-phone__info" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, padding: 14, borderRadius: 14 }}>
            <span>
              <span style={{ display: "block", fontSize: 11, fontWeight: 800, color: "#475569", letterSpacing: "0.06em" }}>{t("phone.byChart")}</span>
              <span style={{ display: "block", fontSize: 28, fontWeight: 900, letterSpacing: "-0.03em", color: "#0f172a" }}>
                {n(preview.litres, 0)} {t("units.l")}
              </span>
            </span>
            <span style={{ textAlign: "right", fontSize: 12, color: "#475569" }}>{t("phone.chartVersion", { version: preview.calibration_version })}</span>
          </div>
        ) : null}

        {previewError ? <div role="alert" className="fuel-alert is-red"><span>{errorText(previewError)}</span></div> : null}

        {change !== null ? (
          <div role="status" className={`fuel-alert ${bigChange ? "is-orange" : "is-blue"}`}>
            <span>
              {t("phone.changeSince", { diff: `${change > 0 ? "+" : ""}${n(change, 0)}` })}
              {bigChange ? <span style={{ display: "block" }}>{t("phone.dipAgain")}</span> : null}
            </span>
          </div>
        ) : null}

        <label className="fuel-check" style={{ padding: "0 12px", borderRadius: 12, background: "#ffffff", border: "1px solid #e2e8f0" }}>
          <input type="checkbox" checked={water} onChange={(event) => setWater(event.target.checked)} />
          {t("phone.water")}
        </label>

        <p className="fuel-note" style={{ margin: 0 }}>{t("phone.bookComing")}</p>
        {saveError ? <div role="alert" className="fuel-alert is-red"><span>{saveError}</span></div> : null}
        {!online ? <div role="alert" className="fuel-alert is-orange"><span>{t("fill.onlineOnly")}</span></div> : null}

        <button type="submit" className="fuel-phone__save" disabled={!online || !preview || saving}>
          {saving ? t("common.saving") : t("phone.saveDip")}
        </button>
      </form>
    </>
  );
}

export default PhoneDip;
