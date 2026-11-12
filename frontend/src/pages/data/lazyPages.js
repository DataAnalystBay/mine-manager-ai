import { lazy } from "react";

/* Data Management pages, loaded on demand. */

export const DataOverview = lazy(() => import("./DataOverview"));
export const DataSources = lazy(() => import("./DataSources"));
export const DataImports = lazy(() => import("./DataImports"));
export const DataQuality = lazy(() => import("./DataQuality"));
export const DataHistory = lazy(() => import("./DataHistory"));
export const DataMasterData = lazy(() => import("./DataMasterData"));
export const DataKpis = lazy(() => import("./DataKpis"));
