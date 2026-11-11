import { Link } from "react-router-dom";

import { getSetupSummary } from "../../api/dispatchApi";
import useAuth from "../../hooks/useAuth";
import useModules from "../../hooks/useModules";
import { isLoadChecker } from "../../utils/dispatchRoles";
import { DispatchPage, MessageBar } from "./components/ui";
import useDispatchText from "./useDispatchText";
import { useLoad } from "./setup/helpers";

/*
 * Mine Dispatch home. Until the shift pages arrive (D3–D6) it shows
 * what the module does and what setup still needs before a first shift.
 */

const MISSING_TAB = {
  shift_patterns: "shifts",
  materials: "materials",
  load_factors: "materials",
  load_points: "points",
  dump_points: "points",
  routes: "points",
  delay_reasons: "reasons",
  haul_trucks: "equipment",
  loading_units: "equipment",
};

function SetupProgress() {
  const { d } = useDispatchText();
  const { data } = useLoad(getSetupSummary, 0);
  if (!data) {
    return null;
  }
  return (
    <section className="dp-card" aria-labelledby="dp-progress-title">
      <div className="dp-card__head">
        <h2 className="dp-h2" id="dp-progress-title">{d("home.progressTitle")}</h2>
        <Link to="/app/dispatch/setup">{d("home.openSetup")}</Link>
      </div>
      {data.missing.length ? (
        <ul className="dp-sources">
          {data.missing.map((key) => (
            <li key={key}>
              <span>{d(`home.missing.${key}`)}</span>
              <Link to={`/app/dispatch/setup?tab=${MISSING_TAB[key] || "equipment"}`}>{d("common.edit")}</Link>
            </li>
          ))}
        </ul>
      ) : (
        <div className="dp-card__body">{d("home.progressDone")}</div>
      )}
    </section>
  );
}

function DispatchHome() {
  const { d } = useDispatchText();
  const { user } = useAuth();
  const { modules, loading } = useModules();

  if (loading) {
    return null;
  }

  return (
    <DispatchPage title={d("home.title")} subtitle={d("home.lead")}>
      {modules.dispatch ? (
        <>
          <MessageBar>{d("home.building")}</MessageBar>
          {isLoadChecker(user?.role) ? <MessageBar tone="warning">{d("home.phoneLater")}</MessageBar> : <SetupProgress />}
        </>
      ) : (
        <MessageBar tone="warning">{d("home.notLicensed")}</MessageBar>
      )}
    </DispatchPage>
  );
}

export default DispatchHome;
