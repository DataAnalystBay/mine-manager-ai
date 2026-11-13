import axios from "axios";
import { API_URL } from "../config/apiConfig";

/*
 * Data Management API client (Phase 1). The backend resolves the site
 * from the signed-in user; company_id / mine_id are never sent.
 * Errors carry `dataCode` (from { code, message }) for translated text.
 */

const client = axios.create({
  baseURL: API_URL,
  headers: { "Content-Type": "application/json" },
  timeout: 30000,
});

client.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token") || localStorage.getItem("token");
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
      error.dataCode = detail.code;
      error.dataDetail = detail;
      message = detail.message || detail.code || message;
    } else if (Array.isArray(detail)) {
      message = detail.map((item) => item?.msg || "Validation error").join(", ");
    } else if (!error?.response) {
      error.dataCode = "network";
      message = "No connection to the server.";
    } else if (error?.message) {
      message = error.message;
    }
    error.userMessage = message;
    return Promise.reject(error);
  }
);

const data = (request) => request.then((response) => response.data);

export const getOverview = (month) => data(client.get("/data/overview", { params: month ? { month } : {} }));

export const listDatasets = () => data(client.get("/data/datasets"));

export const listSources = () => data(client.get("/data/sources"));

export const updateSource = (id, body) => data(client.patch(`/data/sources/${id}`, body));

export const listPeople = () => data(client.get("/data/people"));

export const getGrid = (params) => data(client.get("/data/grid", { params }));

export const getMyWork = () => data(client.get("/data/my-work"));

export const getTodo = (scope) => data(client.get("/data/todo", { params: scope ? { scope } : {} }));

export const getSetup = () => data(client.get("/data/setup"));

export const markSetupStep = (step, done) => data(client.put(`/data/setup/${step}`, { done }));

export const listImports = (dataset) => data(client.get("/data/imports", { params: dataset ? { dataset } : {} }));

export const getImport = (id) => data(client.get(`/data/imports/${id}`));

/* `choice` is the sheet and/or header row (1-based) a person chose for this file. */
export const createImport = (dataset, file, choice = {}) => {
  const form = new FormData();
  form.append("dataset", dataset);
  form.append("file", file);
  if (choice.sheet) form.append("sheet", choice.sheet);
  if (choice.header_row) form.append("header_row", String(choice.header_row));
  return data(client.post("/data/imports", form, { headers: { "Content-Type": "multipart/form-data" }, timeout: 120000 })).catch((error) => {
    // Upload-specific text (board 04b): the connection dropped, or this role cannot upload.
    if (error?.dataCode === "network") error.dataCode = "upload_network";
    else if (error?.response?.status === 403 && !error.dataCode) error.dataCode = "upload_forbidden";
    throw error;
  });
};

export const setImportMapping = (id, mapping, options) => data(client.put(`/data/imports/${id}/mapping`, { mapping, options }));

export const checkImport = (id) => data(client.post(`/data/imports/${id}/check`, {}, { timeout: 120000 }));

export const publishImport = (id, acceptWarnings) =>
  data(client.post(`/data/imports/${id}/publish`, { accept_warnings: Boolean(acceptWarnings) }, { timeout: 120000 }));

export const undoImport = (id) => data(client.post(`/data/imports/${id}/undo`, {}, { timeout: 120000 }));

export const discardImport = (id) => data(client.post(`/data/imports/${id}/discard`, {}));

export const downloadTemplate = async (dataset) => {
  const response = await client.get(`/data/templates/${dataset}.xlsx`, { responseType: "blob" });
  const url = URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${dataset.replace(".", "_")}_template.xlsx`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

export const listIssues = (params) => data(client.get("/data/issues", { params }));

export const updateIssue = (id, body) => data(client.patch(`/data/issues/${id}`, body));

export const getHistory = (params) => data(client.get("/data/history", { params }));

export const getMasterData = () => data(client.get("/data/master-data"));

export const listKpis = () => data(client.get("/data/kpis"));
