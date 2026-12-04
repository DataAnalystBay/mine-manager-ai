import lazyPage from "../../utils/lazyPage";

/* Data Management pages, loaded on demand. */

export const DataHome = lazyPage(() => import("./DataHome"));
export const DataOverview = lazyPage(() => import("./DataOverview"));
export const DataMyWork = lazyPage(() => import("./DataMyWork"));
export const DataFirstDay = lazyPage(() => import("./DataFirstDay"));
export const DataPhone = lazyPage(() => import("./DataPhone"));
export const DataSources = lazyPage(() => import("./DataSources"));
export const DataImports = lazyPage(() => import("./DataImports"));
export const DataQuality = lazyPage(() => import("./DataQuality"));
export const DataHistory = lazyPage(() => import("./DataHistory"));
export const DataMasterData = lazyPage(() => import("./DataMasterData"));
export const DataKpis = lazyPage(() => import("./DataKpis"));
