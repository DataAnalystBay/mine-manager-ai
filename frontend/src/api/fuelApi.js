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
