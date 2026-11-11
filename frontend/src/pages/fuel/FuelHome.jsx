import { useEffect, useState } from "react";

import { getSetupProgress } from "../../api/fuelApi";
import FuelFirstDay from "./FuelFirstDay";
import FuelOverview from "./FuelOverview";
import useFuelText from "./useFuelText";

/*
 * Fuel home (/app/fuel): the First day checklist until 14 days of fills
 * are collected (board 10), then the Overview (board 01). Both stay
 * reachable on their own routes.
 */

function FuelHome() {
  const { t } = useFuelText();
  const [ready, setReady] = useState(null);

  useEffect(() => {
    let active = true;
    getSetupProgress()
      .then((progress) => active && setReady(progress.baseline_days_collected >= progress.baseline_days_required))
      .catch(() => active && setReady(false));
    return () => {
      active = false;
    };
  }, []);

  if (ready === null) {
    return <div className="fuel-page"><p role="status" className="fuel-subtitle">{t("common.loading")}</p></div>;
  }
  return ready ? <FuelOverview /> : <FuelFirstDay />;
}

export default FuelHome;
