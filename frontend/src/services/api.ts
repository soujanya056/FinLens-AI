import axios from "axios";

/**
 * Centralized API base URL loaded from VITE_API_BASE_URL.
 * Falls back to localhost:8000 only if the env variable is unset during local dev.
 */
export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL?.trim() || "http://localhost:8000"
).replace(/\/+$/, "");

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: {
    Accept: "application/json",
    "Content-Type": "application/json",
  },
});
