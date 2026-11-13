import { Route } from "react-router-dom";

import ProtectedRoute from "../../components/ProtectedRoute";
import {
  DataFirstDay,
  DataHistory,
  DataHome,
  DataImports,
  DataKpis,
  DataMasterData,
  DataMyWork,
  DataOverview,
  DataPhone,
  DataQuality,
  DataSources,
} from "./lazyPages";

/*
 * Data Management routes (inside the main layout, under /app), kept out
 * of App.jsx so module route changes never touch the same lines.
 * /app/data sends Superintendents to My work and managers to Data health.
 */
export function dataAppRoutes() {
  return (
    <>
      <Route path="data" element={<DataHome />} />
      <Route path="data/health" element={<DataOverview />} />
      <Route path="data/my-work" element={<DataMyWork />} />
      <Route path="data/first-day" element={<DataFirstDay />} />
      <Route path="data/sources" element={<DataSources />} />
      <Route path="data/imports" element={<DataImports />} />
      <Route path="data/quality" element={<DataQuality />} />
      <Route path="data/history" element={<DataHistory />} />
      <Route path="data/master-data" element={<DataMasterData />} />
      <Route path="data/kpis" element={<DataKpis />} />
    </>
  );
}

/* The phone screen (board M1): full screen, outside the main layout. */
export function dataPhoneRoutes() {
  return (
    <Route
      path="/app/data/phone"
      element={
        <ProtectedRoute>
          <DataPhone />
        </ProtectedRoute>
      }
    />
  );
}
