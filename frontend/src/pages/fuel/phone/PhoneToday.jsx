import { useCallback, useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useOutletContext } from "react-router-dom";
import CheckIcon from "@mui/icons-material/Check";

import { getToday } from "../../../api/fuelApi";
import useAuth from "../../../hooks/useAuth";
import { isFuelAttendant } from "../../../utils/fuelRoles";
import useFuelText from "../useFuelText";
import PhoneHeader from "./PhoneHeader";

/* Target Design M3 — the attendant's fills today. */

function PhoneToday() {
  const { t, n, time, day, errorText } = useFuelText();
  const { online } = useOutletContext();
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [toast, setToast] = useState(location.state?.saved || null);

  const load = useCallback(() => {
    getToday()
      .then((result) => {
        setData(result);
        setError(null);
      })
      .catch(setError);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!toast) return undefined;
    const timer = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(timer);
  }, [toast]);

  const toReview = data ? data.items.filter((item) => item.status === "needs_review").length : 0;

  const signOut = () => {
    logout();
    navigate("/login", { replace: true });
  };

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

        {data && data.items.length === 0 ? <div className="fuel-empty">{t("phone.noFillsToday")}</div> : null}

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

        {!data && !error ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}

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
