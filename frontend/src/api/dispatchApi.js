import axios from "axios";
import { API_URL } from "../config/apiConfig";

/*
 * Mine Dispatch API client.
 * company_id / mine_id are never sent: the backend resolves the site
 * from the signed-in user. Rule errors arrive as { code, message };
 * the page shows a translated message for the code.
 */

const client = axios.create({
  baseURL: API_URL,
  headers: { "Content-Type": "application/json" },
  timeout: 20000,
});

client.interceptors.request.use((config) => {
  const token =
    localStorage.getItem("access_token") ||
    localStorage.getItem("token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

client.interceptors.response.use(
  (response) => response,
  (error) => {
    const detail = error?.response?.data?.detail;
    let message = "An unexpected error occurred.";
    if (typeof detail === "string") {
      message = detail;
    } else if (detail && typeof detail === "object" && !Array.isArray(detail)) {
      error.dispatchCode = detail.code;
      message = detail.message || detail.code || message;
    } else if (Array.isArray(detail)) {
      error.dispatchCode = "validation";
      message = detail
        .map((item) => {
          const where = Array.isArray(item?.loc)
            ? item.loc.filter((part) => part !== "body").join(".")
            : "";
          const what = String(item?.msg || "Validation error").replace(/^Value error, /, "");
          return where ? `${where}: ${what}` : what;
        })
        .join(", ");
    } else if (!error?.response) {
      error.dispatchCode = "network";
      message = "No connection to the server.";
    }
    error.status = error?.response?.status;
    error.userMessage = message;
    return Promise.reject(error);
  }
);

const data = (request) => request.then((response) => response.data);

/* Setup (board 08) -------------------------------------------- */

export const getSetupSummary = () => data(client.get("/dispatch/setup/summary"));
export const createDefaults = () => data(client.post("/dispatch/setup/defaults"));
export const getDataSources = () => data(client.get("/dispatch/data-sources"));

export const getSettings = () => data(client.get("/dispatch/settings"));
export const updateSettings = (body) => data(client.put("/dispatch/settings", body));

export const listShiftPatterns = () => data(client.get("/dispatch/shift-patterns"));
export const createShiftPattern = (body) => data(client.post("/dispatch/shift-patterns", body));
export const updateShiftPattern = (id, body) => data(client.patch(`/dispatch/shift-patterns/${id}`, body));

export const listCrews = () => data(client.get("/dispatch/crews"));
export const createCrew = (body) => data(client.post("/dispatch/crews", body));
export const updateCrew = (id, body) => data(client.patch(`/dispatch/crews/${id}`, body));

export const listMaterials = () => data(client.get("/dispatch/materials"));
export const createMaterial = (body) => data(client.post("/dispatch/materials", body));
export const updateMaterial = (id, body) => data(client.patch(`/dispatch/materials/${id}`, body));

export const listLoadFactors = (params = {}) => data(client.get("/dispatch/load-factors", { params }));
export const createLoadFactor = (body) => data(client.post("/dispatch/load-factors", body));
export const voidLoadFactor = (id, reason) => data(client.post(`/dispatch/load-factors/${id}/void`, { reason }));

export const listPoints = () => data(client.get("/dispatch/points"));
export const createPoint = (body) => data(client.post("/dispatch/points", body));
export const updatePoint = (id, body) => data(client.patch(`/dispatch/points/${id}`, body));

export const listRoutes = () => data(client.get("/dispatch/routes"));
export const createRoute = (body) => data(client.post("/dispatch/routes", body));
export const updateRoute = (id, body) => data(client.patch(`/dispatch/routes/${id}`, body));

export const listDelayReasons = () => data(client.get("/dispatch/delay-reasons"));
export const createDelayReason = (body) => data(client.post("/dispatch/delay-reasons", body));
export const updateDelayReason = (id, body) => data(client.patch(`/dispatch/delay-reasons/${id}`, body));

export const listAlertRules = () => data(client.get("/dispatch/alert-rules"));
export const updateAlertRule = (key, body) => data(client.patch(`/dispatch/alert-rules/${key}`, body));

/* Shared equipment registry, as Dispatch shows it ------------- */

export const listDispatchEquipment = () => data(client.get("/dispatch/equipment"));
export const createEquipment = (body) => data(client.post("/equipment", body));
export const updateEquipment = (id, body) => data(client.patch(`/equipment/${id}`, body));

/* Shifts, plans and assignments (board 03) -------------------- */

export const getCurrentShift = () => data(client.get("/dispatch/shifts/current"));
export const getNearbyShifts = (params = {}) => data(client.get("/dispatch/shifts/nearby", { params }));
export const getShift = (id) => data(client.get(`/dispatch/shifts/${id}`));
export const listPeople = (role = "load checker") => data(client.get("/dispatch/people", { params: { role } }));

export const getShiftPlan = (shiftId) => data(client.get(`/dispatch/shifts/${shiftId}/plan`));
export const createPlan = (shiftId, body = {}) => data(client.post(`/dispatch/shifts/${shiftId}/plan`, body));
export const savePlan = (planId, body) => data(client.put(`/dispatch/plans/${planId}`, body));
export const checkPlan = (planId) => data(client.post(`/dispatch/plans/${planId}/check`));
export const publishPlan = (planId) => data(client.post(`/dispatch/plans/${planId}/publish`));
export const reopenPlan = (planId) => data(client.post(`/dispatch/plans/${planId}/reopen`));

export const listAssignments = (shiftId) => data(client.get(`/dispatch/shifts/${shiftId}/assignments`));

/* Trips (board 04) ------------------------------------------- */

export const listTrips = (params) => data(client.get("/dispatch/trips", { params }));
export const createTrip = (body) => data(client.post("/dispatch/trips", body));
export const dumpTrip = (id, body) => data(client.post(`/dispatch/trips/${id}/dump`, body));
export const correctTrip = (id, body) => data(client.post(`/dispatch/trips/${id}/correct`, body));
export const markTripReviewed = (id, note) => data(client.post(`/dispatch/trips/${id}/mark-reviewed`, { note: note || null }));
export const getTripHistory = (id) => data(client.get(`/dispatch/trips/${id}/history`));

/* Delays (board 05) ------------------------------------------ */

export const listDelays = (params) => data(client.get("/dispatch/delays", { params }));
export const createDelay = (body) => data(client.post("/dispatch/delays", body));
export const endDelay = (id, endedAt) => data(client.post(`/dispatch/delays/${id}/end`, { ended_at: endedAt || null }));
export const correctDelay = (id, body) => data(client.post(`/dispatch/delays/${id}/correct`, body));
export const getDelayHistory = (id) => data(client.get(`/dispatch/delays/${id}/history`));
export const notifyMaintenance = (id) => data(client.post(`/dispatch/delays/${id}/notify-maintenance`));
export const ackMaintenance = (id, body) => data(client.post(`/dispatch/delays/${id}/maintenance-ack`, body));
export const getTimeModel = (shiftId) => data(client.get(`/dispatch/shifts/${shiftId}/time-model`));

/* Excel import (plan, trips, delays) ------------------------- */

export const listImports = () => data(client.get("/dispatch/imports"));
export const getImport = (id) => data(client.get(`/dispatch/imports/${id}`));
export const uploadImport = ({ dataset, file, shiftId, dateFormat, dateBasis }) => {
  const form = new FormData();
  form.append("dataset", dataset);
  form.append("file", file);
  if (shiftId) form.append("shift_id", String(shiftId));
  if (dateFormat) form.append("date_format", dateFormat);
  if (dateBasis) form.append("date_basis", dateBasis);
  return data(client.post("/dispatch/imports", form, { headers: { "Content-Type": "multipart/form-data" }, timeout: 120000 }));
};
export const setImportMapping = (id, mapping, options) =>
  data(client.put(`/dispatch/imports/${id}/mapping`, { mapping, options }));
export const saveImportAliases = (id, matches) => data(client.post(`/dispatch/imports/${id}/aliases`, { matches }));
export const commitImport = (id) => data(client.post(`/dispatch/imports/${id}/commit`, null, { timeout: 120000 }));
export const undoImport = (id) => data(client.post(`/dispatch/imports/${id}/undo`, null, { timeout: 120000 }));

/* Shift report, handover notes, alerts (board 07, D4) -------- */

export const getShiftReport = (shiftId) => data(client.get(`/dispatch/shifts/${shiftId}/report`));
export const approveShiftReport = (shiftId) =>
  data(client.post(`/dispatch/shifts/${shiftId}/report/approve`, { confirmed: true }));
export const returnShiftReport = (shiftId, reason) =>
  data(client.post(`/dispatch/shifts/${shiftId}/report/return`, { reason }));
export const emailShiftReport = (shiftId, dryRun) =>
  data(client.post(`/dispatch/shifts/${shiftId}/report/email`, { dry_run: dryRun }, { timeout: 60000 }));
export const listHandoverNotes = (shiftId) => data(client.get(`/dispatch/shifts/${shiftId}/handover-notes`));
export const addHandoverNote = (shiftId, body) => data(client.post(`/dispatch/shifts/${shiftId}/handover-notes`, body));
export const listAlerts = (params) => data(client.get("/dispatch/alerts", { params }));
export const acknowledgeAlert = (id) => data(client.post(`/dispatch/alerts/${id}/ack`));
export const previewMorningEmail = () => data(client.get("/dispatch/email/morning/preview"));
export const getEmailLog = () => data(client.get("/dispatch/email/log"));

/* Overview, productivity and the live board (01, 06, 02 · D5) */

export const getOverview = (shiftId) =>
  data(client.get("/dispatch/overview", { params: shiftId ? { shift_id: shiftId } : {} }));
export const getProductivity = (params) => data(client.get("/dispatch/productivity", { params, timeout: 60000 }));
export const getLive = (shiftId, after) =>
  data(client.get(`/dispatch/shifts/${shiftId}/live`, { params: after ? { after } : {} }));
export const getShiftEvents = (shiftId, after) =>
  data(client.get(`/dispatch/shifts/${shiftId}/events`, { params: after ? { after } : {} }));
export const previewMove = (shiftId, body) => data(client.post(`/dispatch/shifts/${shiftId}/assignments/preview`, body));
export const moveTruck = (shiftId, body) => data(client.post(`/dispatch/shifts/${shiftId}/assignments`, body));

/* Files ------------------------------------------------------ */

// Download a file the API builds (Excel), with the sign-in header.
export async function downloadFile(path, params, filename) {
  const response = await client.get(path, { params, responseType: "blob", timeout: 120000 });
  const url = URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const downloadTripsExcel = (params, filename) => downloadFile("/dispatch/trips/export.xlsx", params, filename);
export const downloadDelaysExcel = (params, filename) => downloadFile("/dispatch/delays/export.xlsx", params, filename);
export const downloadReportPdf = (shiftId, filename) => downloadFile(`/dispatch/shifts/${shiftId}/report.pdf`, {}, filename);
export const downloadReportExcel = (shiftId, filename) => downloadFile(`/dispatch/shifts/${shiftId}/report.xlsx`, {}, filename);
export const downloadImportTemplate = (dataset) =>
  downloadFile(`/dispatch/imports/template/${dataset}`, {}, `dispatch_${dataset}_template.xlsx`);
