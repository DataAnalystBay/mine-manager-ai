import { useEffect, useState } from "react";
import { useNavigate, useOutletContext } from "react-router-dom";

import { listTanks } from "../../../api/fuelApi";
import useAuth from "../../../hooks/useAuth";
import DeliveryForm from "../DeliveryForm";
import useFuelText from "../useFuelText";
import PhoneHeader from "./PhoneHeader";

/*
 * Target Design M5 — receive a delivery on the phone. Photos and
 * signatures come later; the driver and attendant confirm together.
 */

function PhoneDelivery() {
  const { t, n, errorText } = useFuelText();
  const { online } = useOutletContext();
  const { user } = useAuth();
  const navigate = useNavigate();

  const [tanks, setTanks] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    listTanks({ active_only: true })
      .then(setTanks)
      .catch(setError);
  }, []);

  return (
    <>
      <PhoneHeader title={t("delivery.title")} sub={user?.full_name || ""} online={online} />
      <div className="fuel-phone__body">
        {error ? <div role="alert" className="fuel-alert is-red"><span>{errorText(error)}</span></div> : null}
        {!tanks && !error ? <p role="status" className="fuel-note">{t("common.loading")}</p> : null}
        {tanks && tanks.length === 0 ? <div className="fuel-empty">{t("tanks.noTanks")}</div> : null}
        {tanks && tanks.length > 0 ? (
          <DeliveryForm
            tanks={tanks}
            variant="phone"
            source="phone"
            onSaved={(row) =>
              navigate("/app/fuel/phone/today", { state: { saved: t("delivery.saved", { litres: n(row.litres, 0) }) } })
            }
          />
        ) : null}
      </div>
    </>
  );
}

export default PhoneDelivery;
