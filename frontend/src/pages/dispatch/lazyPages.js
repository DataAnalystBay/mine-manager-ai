import { lazy } from "react";

/* Mine Dispatch pages, loaded on demand. */

export const DispatchHome = lazy(() => import("./DispatchHome"));
export const DispatchSetup = lazy(() => import("./DispatchSetup"));
export const DispatchPlan = lazy(() => import("./DispatchPlan"));
export const DispatchTrips = lazy(() => import("./DispatchTrips"));
export const DispatchDelays = lazy(() => import("./DispatchDelays"));
export const DispatchImport = lazy(() => import("./DispatchImport"));
export const DispatchReport = lazy(() => import("./DispatchReport"));
export const DispatchLive = lazy(() => import("./DispatchLive"));
export const DispatchProductivity = lazy(() => import("./DispatchProductivity"));
