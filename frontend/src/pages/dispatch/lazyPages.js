import { lazy } from "react";

/* Mine Dispatch pages, loaded on demand. */

export const DispatchHome = lazy(() => import("./DispatchHome"));
export const DispatchSetup = lazy(() => import("./DispatchSetup"));
