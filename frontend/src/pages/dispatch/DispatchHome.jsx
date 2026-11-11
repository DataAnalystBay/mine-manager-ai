import { Navigate } from "react-router-dom";

import useAuth from "../../hooks/useAuth";
import useModules from "../../hooks/useModules";
import { isDispatcher, isLoadChecker } from "../../utils/dispatchRoles";
import { DispatchPage, MessageBar } from "./components/ui";
import DispatchOverview from "./DispatchOverview";
import useDispatchText from "./useDispatchText";

/*
 * /app/dispatch. Managers and supervisors see 01 Overview; a dispatcher
 * goes straight to 02 Live board (tech plan, section 7). Load checkers
 * work on the phone screens (D6); until then they see a short note.
 */
function DispatchHome() {
  const { d } = useDispatchText();
  const { user } = useAuth();
  const { modules, loading } = useModules();

  if (loading) {
    return null;
  }
  if (!modules.dispatch) {
    return (
      <DispatchPage title={d("home.title")} subtitle={d("home.lead")}>
        <MessageBar tone="warning">{d("home.notLicensed")}</MessageBar>
      </DispatchPage>
    );
  }
  if (isDispatcher(user?.role)) {
    return <Navigate to="/app/dispatch/live" replace />;
  }
  if (isLoadChecker(user?.role)) {
    return (
      <DispatchPage title={d("home.title")} subtitle={d("home.lead")}>
        <MessageBar tone="warning">{d("home.phoneLater")}</MessageBar>
      </DispatchPage>
    );
  }
  return <DispatchOverview />;
}

export default DispatchHome;
