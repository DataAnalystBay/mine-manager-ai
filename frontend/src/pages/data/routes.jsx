import { Route } from "react-router-dom";

import {
  DataHistory,
  DataImports,
  DataKpis,
  DataMasterData,
  DataOverview,
  DataQuality,
  DataSources,
} from "./lazyPages";

/*
 * Data Management routes (inside the main layout, under /app), kept out
 * of App.jsx so module route changes never touch the same lines.
 */
export function dataAppRoutes() {
  return (
    <>
      <Route path="data" element={<DataOverview />} />
      <Route path="data/sources" element={<DataSources />} />
      <Route path="data/imports" element={<DataImports />} />
      <Route path="data/quality" element={<DataQuality />} />
      <Route path="data/history" element={<DataHistory />} />
      <Route path="data/master-data" element={<DataMasterData />} />
      <Route path="data/kpis" element={<DataKpis />} />
    </>
  );
}
