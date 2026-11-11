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
