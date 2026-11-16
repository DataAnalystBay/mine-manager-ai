import { lazy } from "react";

/* Data Management pages, loaded on demand. */

export const DataHome = lazy(() => import("./DataHome"));
export const DataOverview = lazy(() => import("./DataOverview"));
export const DataMyWork = lazy(() => import("./DataMyWork"));
export const DataFirstDay = lazy(() => import("./DataFirstDay"));
export const DataPhone = lazy(() => import("./DataPhone"));
export const DataSources = lazy(() => import("./DataSources"));
export const DataImports = lazy(() => import("./DataImports"));
export const DataQuality = lazy(() => import("./DataQuality"));
export const DataHistory = lazy(() => import("./DataHistory"));
export const DataMasterData = lazy(() => import("./DataMasterData"));
export const DataKpis = lazy(() => import("./DataKpis"));
