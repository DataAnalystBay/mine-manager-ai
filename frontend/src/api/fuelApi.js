import axios from "axios";
import { API_URL } from "../config/apiConfig";

/*
 * Fuel Management API client (Phase 1).
 * company_id / mine_id are never sent: the backend resolves the
 * tenant from the signed-in user.
 */

const client = axios.create({
  baseURL: API_URL,
  headers: { "Content-Type": "application/json" },
  timeout: 20000,
});

client.interceptors.request.use(
  (config) => {
    const token =
      localStorage.getItem("access_token") ||
      localStorage.getItem("token");

    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    return config;
  },
  (error) => Promise.reject(error)
);

client.interceptors.response.use(
  (response) => response,
  (error) => {
    const detail = error?.response?.data?.detail;
    let message = "An unexpected error occurred.";

    if (typeof detail === "string") {
      message = detail;
    } else if (detail && typeof detail === "object" && !Array.isArray(detail)) {
      // Fuel rules answer { code, message }; the UI shows a
      // translated message for the code.
      error.fuelCode = detail.code;
      message = detail.message || detail.code || message;
    } else if (Array.isArray(detail)) {
      message = detail
        .map((item) => {
          const where = Array.isArray(item?.loc)
            ? item.loc.filter((part) => part !== "body").join(".")
            : "";
          const what = item?.msg || "Validation error";
          return where ? `${where}: ${what}` : what;
        })
        .join(", ");
    } else if (!error?.response) {
      error.fuelCode = "network";
      message = "No connection to the server.";
    } else if (error?.message) {
      message = error.message;
    }

    error.userMessage = message;
    return Promise.reject(error);
  }
);

const data = (request) => request.then((response) => response.data);

/* Modules ---------------------------------------------------- */

export const getModules = () => data(client.get("/modules"));

/* Equipment registry ----------------------------------------- */

export const listEquipment = (params = {}) =>
  data(client.get("/equipment", { params }));

export const createEquipment = (body) =>
  data(client.post("/equipment", body));

export const updateEquipment = (id, body) =>
  data(client.patch(`/equipment/${id}`, body));

/* Tanks, charts, prices, rules ------------------------------- */

export const listTanks = (params = {}) =>
  data(client.get("/fuel/tanks", { params }));

export const createTank = (body) =>
  data(client.post("/fuel/tanks", body));

export const updateTank = (id, body) =>
  data(client.patch(`/fuel/tanks/${id}`, body));

export const getCalibration = (tankId) =>
  data(client.get(`/fuel/tanks/${tankId}/calibration`));

export const uploadCalibration = (tankId, file) => {
  const form = new FormData();
  form.append("file", file);
  return data(
    client.post(`/fuel/tanks/${tankId}/calibration`, form, {
      headers: { "Content-Type": "multipart/form-data" },
    })
  );
};

export const listPrices = () => data(client.get("/fuel/prices"));

export const createPrice = (body) =>
  data(client.post("/fuel/prices", body));

export const getSettings = () => data(client.get("/fuel/settings"));

export const updateSettings = (body) =>
  data(client.put("/fuel/settings", body));

export const getSetupProgress = () =>
  data(client.get("/fuel/setup-progress"));

/* Fills ------------------------------------------------------ */

export const checkFill = (body) =>
  data(client.post("/fuel/transactions/check", body));

export const createFill = (body) =>
  data(client.post("/fuel/transactions", body));

export const listTransactions = (params = {}) =>
  data(client.get("/fuel/transactions", { params }));

export const correctTransaction = (id, body) =>
  data(client.patch(`/fuel/transactions/${id}`, body));

export const getTransactionHistory = (id) =>
  data(client.get(`/fuel/transactions/${id}/history`));

export const getToday = () => data(client.get("/fuel/today"));

/* Dips ------------------------------------------------------- */

export const previewDip = (body) =>
  data(client.post("/fuel/dips/preview", body));

export const createDip = (body) =>
  data(client.post("/fuel/dips", body));

export const listDips = (params = {}) =>
  data(client.get("/fuel/dips", { params }));

/* Phase 2: stock, deliveries, transfers, shifts ------------------ */

export const getStockSummary = () => data(client.get("/fuel/stock/summary"));

export const getTankReconciliation = (tankId, date) =>
  data(client.get(`/fuel/tanks/${tankId}/reconciliation`, { params: date ? { date } : {} }));

export const getTankReconciliationHistory = (tankId, days = 14) =>
  data(client.get(`/fuel/tanks/${tankId}/reconciliation/history`, { params: { days } }));

export const listDeliveries = (limit = 30) =>
  data(client.get("/fuel/deliveries", { params: { limit } }));

export const previewDelivery = (body) =>
  data(client.post("/fuel/deliveries/preview", body));

export const createDelivery = (body) =>
  data(client.post("/fuel/deliveries", body));

export const createTransfer = (body) =>
  data(client.post("/fuel/transfers", body));

export const getCurrentShift = () => data(client.get("/fuel/shift/current"));

export const closeShift = (body) => data(client.post("/fuel/shift/close", body));

/* Phase 2: import and data quality ------------------------------- */

export const uploadImport = (dataset, file) => {
  const form = new FormData();
  form.append("dataset", dataset);
  form.append("file", file);
  return data(
    client.post("/fuel/imports", form, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 60000,
    })
  );
};

export const setImportMapping = (id, body) =>
  data(client.put(`/fuel/imports/${id}/mapping`, body, { timeout: 60000 }));

export const saveImportMatches = (id, matches) =>
  data(client.post(`/fuel/imports/${id}/aliases`, { matches }, { timeout: 60000 }));

export const commitImport = (id) =>
  data(client.post(`/fuel/imports/${id}/commit`, null, { timeout: 120000 }));

export const undoImport = (id) => data(client.post(`/fuel/imports/${id}/undo`));

export const listImports = () => data(client.get("/fuel/imports"));

export const getDataQuality = (month) =>
  data(client.get("/fuel/data-quality", { params: month ? { month } : {} }));

export const downloadImportTemplate = async (dataset) => {
  const response = await client.get(`/fuel/imports/templates/${dataset}`, { responseType: "blob" });
  const url = URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = url;
  link.download = `fuel_${dataset}_template.xlsx`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

/* Phase 3: overview, consumption, anomalies, plans ----------------- */

export const getOverview = (month) =>
  data(client.get("/fuel/overview", { params: month ? { month } : {}, timeout: 60000 }));

export const getConsumption = ({ from, to, equipmentClass } = {}) =>
  data(
    client.get("/fuel/consumption", {
      params: {
        ...(from ? { from } : {}),
        ...(to ? { to } : {}),
        ...(equipmentClass ? { class: equipmentClass } : {}),
      },
      timeout: 60000,
    })
  );

export const getBaselines = () => data(client.get("/fuel/baselines", { timeout: 60000 }));

export const listPlans = () => data(client.get("/fuel/plans"));

export const setPlan = (month, litres) =>
  data(client.put(`/fuel/plans/${month}`, { litres }));

export const listAnomalies = (params = {}) =>
  data(client.get("/fuel/anomalies", { params, timeout: 60000 }));

export const getAnomaly = (id) => data(client.get(`/fuel/anomalies/${id}`));

export const investigateAnomaly = (id) =>
  data(client.post(`/fuel/anomalies/${id}/investigate`));

export const closeAnomaly = (id, body) =>
  data(client.post(`/fuel/anomalies/${id}/close`, body));

/* Phase 4: actions, savings, monthly report, email ---------------- */

export const listActions = () => data(client.get("/fuel/actions", { timeout: 60000 }));

export const getAction = (id) => data(client.get(`/fuel/actions/${id}`));

export const createAction = (body) => data(client.post("/fuel/actions", body));

export const updateAction = (id, body) => data(client.patch(`/fuel/actions/${id}`, body));

export const measureAction = (id) => data(client.post(`/fuel/actions/${id}/measure`));

export const verifyAction = (id, body) => data(client.post(`/fuel/actions/${id}/verify`, body));

export const getMonthlyReport = (month, lang) =>
  data(client.get("/fuel/reports/monthly", { params: { ...(month ? { month } : {}), ...(lang ? { lang } : {}) }, timeout: 60000 }));

export const downloadMonthlyPdf = async (month, lang) => {
  const response = await client.get("/fuel/reports/monthly.pdf", {
    params: { ...(month ? { month } : {}), ...(lang ? { lang } : {}) },
    responseType: "blob",
    timeout: 120000,
  });
  const url = URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = url;
  link.download = `fuel_report_${month || "month"}.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

export const getMorningPreview = () => data(client.get("/fuel/reports/morning-preview", { timeout: 60000 }));

export const sendReport = (kind, month) =>
  data(client.post("/fuel/reports/send", { kind, ...(month ? { month } : {}) }, { timeout: 120000 }));

export const getEmailSettings = () => data(client.get("/fuel/email-settings"));

export const updateEmailSettings = (body) => data(client.put("/fuel/email-settings", body));

export const getEmailLog = () => data(client.get("/fuel/email-log"));

/* Phase 5: planning, connectors ---------------------------------- */

export const getPlanning = (month) =>
  data(client.get("/fuel/planning", { params: month ? { month } : {}, timeout: 60000 }));

export const createPurchaseRequest = (body) => data(client.post("/fuel/planning/purchase-request", body));

export const listFeedKeys = () => data(client.get("/fuel/feed-keys"));

export const createFeedKey = (name) => data(client.post("/fuel/feed-keys", { name }));

export const revokeFeedKey = (id) => data(client.post(`/fuel/feed-keys/${id}/revoke`));

export const listFeedEvents = () => data(client.get("/fuel/feed-events"));

export const getWialon = () => data(client.get("/fuel/connectors/wialon"));

export const saveWialon = (body) => data(client.put("/fuel/connectors/wialon", body));

export const testWialon = () => data(client.post("/fuel/connectors/wialon/test", {}, { timeout: 60000 }));
