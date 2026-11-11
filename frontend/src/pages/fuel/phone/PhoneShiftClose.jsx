import { useEffect, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";

import { closeShift, getCurrentShift } from "../../../api/fuelApi";
import useAuth from "../../../hooks/useAuth";
import useFuelText from "../useFuelText";
import PhoneHeader from "./PhoneHeader";

/*
 * Target Design M6 — end of shift. Each tank the attendant used is
 * balanced from its opening dip to a closing dip; the close stays off
 * until every one of those tanks has its closing dip.
 */

function Row({ label, value, strong }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", gap: 12, fontSize: 13, fontWeight: strong ? 850 : 600 }}>
      <span style={{ color: "#334155" }}>{label}</span>
      <span>{value}</span>
    </div>
  );
}

function PhoneShiftClose() {
  const { t, n, time, errorText } = useFuelText();
  const { online } = useOutletContext();
  const { user } = useAuth();
  const navigate = useNavigate();

  const [shift, setShift] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [meters, setMeters] = useState({});
  const [handover, setHandover] = useState("");
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(null);

  useEffect(() => {
    getCurrentShift().then(setShift).catch(setLoadError);
  }, []);

  const setMeter = (tankId, key) => (event) =>
    setMeters({ ...meters, [tankId]: { ...meters[tankId], [key]: event.target.value } });

  const close = async () => {
    setSaving(true);
    setSaveError(null);
    const number = (value) => (value === undefined || value === "" ? null : Number(value));
    try {
      const result = await closeShift({
        handover_to_user_id: handover ? Number(handover) : null,
        note: note.trim() || null,
        lines: shift.lines.map((line) => ({
          tank_id: line.tank_id,
          totalizer_start: number(meters[line.tank_id]?.start),
          totalizer_end: number(meters[line.tank_id]?.end),
        })),
      });
      navigate("/app/fuel/phone/today", {
        state: { saved: t("shift.closed", { fills: n(result.fills, 0), litres: n(result.litres, 0) }) },
      });
    } catch (error) {
      setSaveError(errorText(error));
      setSaving(false);
    }
  };

  const sub = shift ? t("shift.since", { at: time(shift.started_at), name: user?.full_name || "" }) : user?.full_name || "";

  return (
    <>
      <PhoneHeader title={t("shift.title")} sub={sub} online={online}>
        <div className="fuel-phone__stats">
          <div className="fuel-phone__stat"><b>{shift ? n(shift.fills, 0) : "—"}</b><span>{t("shift.fills")}</span></div>
          <div className="fuel-phone__stat"><b>{shift ? `${n(shift.litres, 0)} ${t("units.l")}` : "—"}</b><span>{t("shift.dispensed")}</span></div>
          <div className="fuel-phone__stat"><b>{shift ? n(shift.needs_review, 0) : "—"}</b><span>{t("shift.toReview")}</span></div>
        </div>
      </PhoneHeader>

      <div className="fuel-phone__body">
        <Link className="fuel-btn" to="/app/fuel/phone/today" style={{ alignSelf: "flex-start" }}>{t("shift.back")}</Link>
        {loadError ? <div role="alert" className="fuel-alert is-red"><span>{errorText(loadError)}</span></div> : null}
        {!shift && !loadError ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}
        {shift && shift.fills === 0 ? <div className="fuel-empty">{t("shift.empty")}</div> : null}

        {shift && shift.lines.length > 0 ? (
          <>
            <div className="fuel-phone__label">{t("shift.balance")}</div>
            <ul className="fuel-phone__list">
              {shift.lines.map((line) => {
                const status = line.needs_closing_dip ? "needsDip" : line.within_tolerance ? "within" : "outside";
                const pill = { needsDip: "is-orange", within: "is-green", outside: "is-orange" }[status];
                return (
                  <li key={line.tank_id} className={`fuel-phone__item${status !== "within" ? " is-check" : ""}`} style={{ flexDirection: "column", alignItems: "stretch", gap: 8 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <strong style={{ fontSize: 16 }}>{line.tank_code}</strong>
                      <span className={`fuel-pill ${pill}`}>{t(`shift.${status}`)}</span>
                    </div>
                    {line.opening_litres === null ? (
                      <div className="fuel-note">{t("shift.noOpening")}</div>
                    ) : (
                      <>
                        <Row label={t("shift.opening", { at: time(line.opening_at) })} value={`${n(line.opening_litres, 0)} ${t("units.l")}`} />
                        <Row label={t("shift.allFills")} value={`− ${n(line.fills, 0)} ${t("units.l")}`} />
                        <Row label={t("shift.myFills", { n: line.my_fills })} value={`${n(line.my_litres, 0)} ${t("units.l")}`} />
                        {line.receipts ? <Row label={t("shift.receipts")} value={`+ ${n(line.receipts, 0)} ${t("units.l")}`} /> : null}
                        {line.transfers_out || line.transfers_in ? (
                          <Row label={t("shift.transfers")} value={`− ${n(line.transfers_out, 0)} / + ${n(line.transfers_in, 0)}`} />
                        ) : null}
                        <Row label={t("shift.expected")} value={`${n(line.expected, 0)} ${t("units.l")}`} strong />
                        {line.closing_litres !== null ? (
                          <>
                            <Row label={t("shift.closing", { at: time(line.closing_at) })} value={`${n(line.closing_litres, 0)} ${t("units.l")}`} />
                            {line.variance !== undefined ? (
                              <Row
                                label={t("shift.variance")}
                                value={`${line.variance > 0 ? "+" : ""}${n(line.variance, 0)} ${t("units.l")} · ${line.variance_pct > 0 ? "+" : ""}${n(line.variance_pct, 2)}%`}
                                strong
                              />
                            ) : null}
                          </>
                        ) : null}
                      </>
                    )}
                    {line.needs_closing_dip ? (
                      <Link className="fuel-btn is-primary" to="/app/fuel/phone/dip">{t("shift.makeDip")}</Link>
                    ) : null}
                    <div className="fuel-phone__label" style={{ marginTop: 4 }}>{t("shift.totalizer")}</div>
                    <div className="fuel-phone__pair">
                      <label className="fuel-field">{t("shift.start")}
                        <input className="fuel-input" type="number" inputMode="decimal" min="0" step="0.1" value={meters[line.tank_id]?.start ?? ""} onChange={setMeter(line.tank_id, "start")} />
                      </label>
                      <label className="fuel-field">{t("shift.end")}
                        <input className="fuel-input" type="number" inputMode="decimal" min="0" step="0.1" value={meters[line.tank_id]?.end ?? ""} onChange={setMeter(line.tank_id, "end")} />
                      </label>
                    </div>
                  </li>
                );
              })}
            </ul>

            <label className="fuel-field">{t("shift.handover")}
              <select className="fuel-select" value={handover} onChange={(event) => setHandover(event.target.value)}>
                <option value="">{t("shift.nobody")}</option>
                {(shift.handover_candidates || []).map((person) => (
                  <option key={person.id} value={person.id}>{person.name}</option>
                ))}
              </select>
            </label>
            <label className="fuel-field">{t("shift.note")}
              <textarea className="fuel-textarea" value={note} onChange={(event) => setNote(event.target.value)} maxLength={2000} />
            </label>

            {saveError ? <div role="alert" className="fuel-alert is-red"><span>{saveError}</span></div> : null}
            <button type="button" className="fuel-phone__save" onClick={close} disabled={!shift.can_close || saving}>
              {saving ? t("common.saving") : t("shift.close")}
            </button>
            {!shift.can_close ? <p className="fuel-phone__hint" style={{ margin: 0 }}>{t("shift.closeHint")}</p> : null}
          </>
        ) : null}
      </div>
    </>
  );
}

export default PhoneShiftClose;
