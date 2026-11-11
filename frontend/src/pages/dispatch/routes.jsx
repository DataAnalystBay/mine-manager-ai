import { Route } from "react-router-dom";

import {
  DispatchDelays,
  DispatchHome,
  DispatchImport,
  DispatchLive,
  DispatchPlan,
  DispatchProductivity,
  DispatchReport,
  DispatchSetup,
  DispatchTrips,
} from "./lazyPages";

/*
 * Mine Dispatch routes, kept out of App.jsx so Fuel and Dispatch
 * route changes never touch the same lines.
 *
 * dispatchAppRoutes(): pages inside the main layout (sidebar), under /app.
 * Phone routes (full screen, M1–M5) are added in phase D6.
 */

export function dispatchAppRoutes() {
  return (
    <>
      <Route path="dispatch" element={<DispatchHome />} />
      <Route path="dispatch/live" element={<DispatchLive />} />
      <Route path="dispatch/plan" element={<DispatchPlan />} />
      <Route path="dispatch/trips" element={<DispatchTrips />} />
      <Route path="dispatch/delays" element={<DispatchDelays />} />
      <Route path="dispatch/import" element={<DispatchImport />} />
      <Route path="dispatch/productivity" element={<DispatchProductivity />} />
      <Route path="dispatch/report" element={<DispatchReport />} />
      <Route path="dispatch/setup" element={<DispatchSetup />} />
    </>
  );
}
