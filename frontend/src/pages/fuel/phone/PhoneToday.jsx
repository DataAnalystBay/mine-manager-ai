import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useOutletContext } from "react-router-dom";
import CheckIcon from "@mui/icons-material/Check";

import { getToday } from "../../../api/fuelApi";
import useAuth from "../../../hooks/useAuth";
import { isFuelAttendant } from "../../../utils/fuelRoles";
import useFuelText from "../useFuelText";
import PhoneHeader from "./PhoneHeader";
import { phoneUserKey, readCache } from "./fuelCache";
import { removeItem, updateItem } from "./offlineQueue";

/* Target Design M2/M3 — the attendant's fills today, with those still
 * waiting on the phone (Waiting / Check) above the ones sent. */

function QueuedFill({ item, userId, units, t, n, time, errorText, onChanged }) {
  const [editing, setEditing] = useState(false);
  const [meter, setMeter] = useState(item.body.hour_meter ?? item.body.odometer ?? "");
  const [litres, setLitres] = useState(item.body.litres);
  const unit = units[item.body.equipment_id];
  const check = item.status === "check";

  const resend = () => {
    const key = item.body.odometer !== undefined && item.body.hour_meter === undefined ? "odometer" : "hour_meter";
    updateItem(userId, item.client_ref, { [key]: meter === "" ? null : Number(meter), litres: Number(litres) });
    setEditing(false);
    onChanged();
  };

  return (
    <li className={`fuel-phone__item${check ? " is-check" : ""}`}>
      <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
        <span className="fuel-phone__item-time">{time(item.recorded_at)}</span>
        <span className="fuel-phone__item-main">
          <b>{unit?.code || `#${item.body.equipment_id}`} · {n(item.body.litres)} {t("units.l")}</b>
          <span>{item.body.meter_broken ? t("flags.meter_broken") : n(item.body.hour_meter ?? item.body.odometer)}</span>
        </span>
        <span style={{ fontSize: 12, fontWeight: 800, color: check ? "#9a3412" : "#1d4ed8" }}>{t(`off.statuses.${item.status}`)}</span>
      </div>
      {check ? (
        <div style={{ fontSize: 12, lineHeight: 1.45, color: "#7c2d12" }}>{errorText({ fuelCode: item.reason, userMessage: item.reason })}</div>
      ) : null}
      {check && editing ? (
        <div className="fuel-phone__pair">
          <label className="fuel-field">{t("fill.litres")}
            <input className="fuel-input" type="number" inputMode="decimal" min="0.1" step="0.1" value={litres} onChange={(e) => setLitres(e.target.value)} />
          </label>
          <label className="fuel-field">{t("fill.hourMeter")}
            <input className="fuel-input" type="number" inputMode="decimal" min="0" step="0.1" value={meter} onChange={(e) => setMeter(e.target.value)} />
          </label>
        </div>
      ) : null}
      {check ? (
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {editing
            ? <button type="button" className="fuel-btn is-primary" onClick={resend}>{t("off.sendNow")}</button>
            : <button type="button" className="fuel-btn" onClick={() => setEditing(true)}>{t("off.fix")}</button>}
          <button
            type="button"
            className="fuel-btn"
            onClick={() => {
              if (window.confirm(t("off.deleteConfirm"))) {
                removeItem(userId, item.client_ref);
                onChanged();
              }
            }}
          >
            {t("off.delete")}
          </button>
        </div>
      ) : null}
    </li>
  );
}

function PhoneToday() {
  const { t, n, time, day, errorText } = useFuelText();
  const { online, queue = [], lastSentAt, flushNow, flushing } = useOutletContext();
  const { user, logout } = useAuth();
  const userId = phoneUserKey(user);
  const location = useLocation();
  const navigate = useNavigate();

  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [unreachable, setUnreachable] = useState(false);
  const [toast, setToast] = useState(location.state?.saved || null);

  const load = useCallback(() => {
    getToday()
      .then((result) => {
        setData(result);
        setError(null);
        setUnreachable(false);
      })
      .catch((err) => {
        // No signal (or too weak to answer) is not an error here: fills
        // are safe on the phone and the queue below still works.
        if (err?.response) setError(err);
        else setUnreachable(true);
      });
  }, []);

  // Also when the signal returns and after each automatic send.
  useEffect(() => {
    load();
  }, [load, online, lastSentAt]);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(timer);
  }, [toast]);

  const toReview = data ? data.items.filter((item) => item.status === "needs_review").length : 0;

  const signOut = () => {
    if (queue.length && !window.confirm(t("off.logoutWarn", { n: queue.length }))) return;
    logout();
    navigate("/login", { replace: true });
  };

  // Sent fills leave the queue: reload the server list to show them.
  const sendNow = async () => {
    const result = await flushNow?.();
    if (result?.sent) load();
  };

  // Machine codes for queued fills come from the phone's cache, which is
  // refreshed together with the queue.
  const queueSize = queue.length;
  const units = useMemo(
    () => (queueSize ? Object.fromEntries((readCache(userId)?.equipment || []).map((unit) => [unit.id, unit])) : {}),
    [userId, queueSize]
  );
  const waiting = queue.filter((item) => item.status === "waiting").length;

  return (
    <>
      <PhoneHeader
        title={t("phone.todayTitle", { date: data ? day(data.date) : "" }).replace(/\s·\s$/, "")}
        sub={user?.full_name || ""}
        online={online}
      >
        <div className="fuel-phone__stats">
          <div className="fuel-phone__stat"><b>{data ? n(data.fills, 0) : "—"}</b><span>{t("phone.fillsToday")}</span></div>
          <div className="fuel-phone__stat"><b>{data ? `${n(data.litres, 0)} ${t("units.l")}` : "—"}</b><span>{t("phone.dispensed")}</span></div>
          <div className="fuel-phone__stat"><b>{data ? n(toReview, 0) : "—"}</b><span>{t("phone.toReview")}</span></div>
        </div>
      </PhoneHeader>

      <div className="fuel-phone__body">
        {toast ? <div role="status" className="fuel-toast">{toast}</div> : null}
        {error ? (
          <div role="alert" className="fuel-alert is-red">
            <span>{errorText(error)}</span>
          </div>
        ) : null}
        {error ? <button type="button" className="fuel-btn" onClick={load}>{t("common.retry")}</button> : null}

        {queue.length ? (
          <div className="fuel-phone__queue" role="status">
            <strong style={{ fontSize: 14 }}>{t("off.banner", { n: queue.length })}</strong>
            <span style={{ fontSize: 12, color: "#7c2d12" }}>
              {lastSentAt ? t("off.lastSent", { time: time(lastSentAt) }) : null}
            </span>
            {waiting ? (
              <button type="button" className="fuel-btn is-primary" onClick={sendNow} disabled={!online || flushing}>
                {flushing ? t("off.sending") : t("off.sendNow")}
              </button>
            ) : null}
            <ul className="fuel-phone__list">
              {queue.map((item) => (
                <QueuedFill
                  key={item.client_ref}
                  item={item}
                  userId={userId}
                  units={units}
                  t={t}
                  n={n}
                  time={time}
                  errorText={errorText}
                  onChanged={() => (online ? sendNow() : null)}
                />
              ))}
            </ul>
          </div>
        ) : null}

        {data && data.items.length === 0 && !queue.length ? <div className="fuel-empty">{t("phone.noFillsToday")}</div> : null}

        {data && data.items.length > 0 ? (
          <ul className="fuel-phone__list" aria-label={t("phone.fillsToday")}>
            {data.items.map((item) => {
              const needsCheck = item.status === "needs_review";
              const meterUnit = item.odometer !== null && item.hour_meter === null ? t("units.km") : t("units.meterH");
              return (
                <li key={item.id} className={`fuel-phone__item${needsCheck ? " is-check" : ""}`}>
                  <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                    <span className="fuel-phone__item-time">{time(item.occurred_at)}</span>
                    <span className="fuel-phone__item-main">
                      <b>{item.equipment_code} · {n(item.litres)} {t("units.l")}</b>
                      <span>
                        {item.meter_broken ? t("flags.meter_broken") : `${n(item.hour_meter ?? item.odometer)} ${meterUnit}`} · {item.tank_code}
                      </span>
                    </span>
                    {needsCheck ? (
                      <span style={{ fontSize: 12, fontWeight: 800, color: "#9a3412" }}>{t("phone.needsCheck")}</span>
                    ) : (
                      <span style={{ display: "flex", alignItems: "center", gap: 4, fontSize: 12, fontWeight: 800, color: "#166534" }}>
                        <CheckIcon sx={{ fontSize: 16 }} aria-hidden="true" />
                        {t("phone.sent")}
                      </span>
                    )}
                  </div>
                  {needsCheck ? (
                    <div style={{ fontSize: 12, lineHeight: 1.45, color: "#7c2d12" }}>
                      {item.flags.map((flag) => t(`flags.${flag}`)).join(" · ")}. {t("phone.askSupervisor")}
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        ) : null}

        {!data && !error && !unreachable && online ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}

        <Link className="fuel-phone__save" to="/app/fuel/phone/shift" style={{ display: "flex", alignItems: "center", justifyContent: "center", textDecoration: "none" }}>
          {t("phone.endShift")}
        </Link>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8 }}>
          {!isFuelAttendant(user?.role) ? (
            <Link className="fuel-btn" to="/app/fuel">{t("phone.backToDesk")}</Link>
          ) : null}
          <button type="button" className="fuel-btn" onClick={signOut}>{t("phone.logout")}</button>
        </div>
      </div>
    </>
  );
}

export default PhoneToday;
