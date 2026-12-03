import axios from "axios";
import { deviceId } from "@/lib/referral";

const BASE = process.env.REACT_APP_BACKEND_URL;
export const API = `${BASE}/api`;

const api = axios.create({ baseURL: API, withCredentials: true });

api.interceptors.request.use((config) => {
  const t = localStorage.getItem("cm_token");
  if (t) config.headers.Authorization = `Bearer ${t}`;
  const d = deviceId();
  if (d) config.headers["X-Device-Id"] = d;
  return config;
});

// An Owner-only action raised by a team member is queued (202), not done — surface it as a message, never as success.
api.interceptors.response.use((res) => {
  if (res.status === 202 && res.data?.queued) {
    const e = new Error("queued");
    e.queued = true;
    e.response = { status: 202, data: { detail: res.data.detail } };
    return Promise.reject(e);
  }
  return res;
});

export default api;

export function formatErr(detail) {
  if (!detail) return "Something went wrong";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map(e => (e?.msg || JSON.stringify(e))).join(", ");
  if (detail?.msg) return detail.msg;
  return String(detail);
}
