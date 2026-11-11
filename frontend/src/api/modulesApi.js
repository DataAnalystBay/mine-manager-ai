import axios from "axios";
import { API_URL } from "../config/apiConfig";

/*
 * Module licensing (shared by Core, Fuel and Dispatch).
 * The backend resolves the site from the signed-in user.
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

/* { core: bool, fuel: bool, dispatch: bool } */
export const getModules = () =>
  client.get("/modules").then((response) => response.data);
