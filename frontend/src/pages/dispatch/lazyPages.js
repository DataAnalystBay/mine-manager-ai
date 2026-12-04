import lazyPage from "../../utils/lazyPage";

/* Mine Dispatch pages, loaded on demand. */

export const DispatchHome = lazyPage(() => import("./DispatchHome"));
export const DispatchSetup = lazyPage(() => import("./DispatchSetup"));
export const DispatchPlan = lazyPage(() => import("./DispatchPlan"));
export const DispatchTrips = lazyPage(() => import("./DispatchTrips"));
export const DispatchDelays = lazyPage(() => import("./DispatchDelays"));
export const DispatchImport = lazyPage(() => import("./DispatchImport"));
export const DispatchReport = lazyPage(() => import("./DispatchReport"));
export const DispatchLive = lazyPage(() => import("./DispatchLive"));
export const DispatchProductivity = lazyPage(() => import("./DispatchProductivity"));
