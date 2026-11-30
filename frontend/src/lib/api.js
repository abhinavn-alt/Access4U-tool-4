import axios from "axios";
import { clearSession, getSessionToken } from "@/lib/auth";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;
export const FILE_BASE = BACKEND_URL;

const http = axios.create({ baseURL: API });

http.interceptors.request.use((config) => {
  const token = getSessionToken();
  if (token) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

http.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error?.response?.status === 401) {
      const url = String(error?.config?.url || "");
      // Don't clear during the launch exchange itself.
      if (!url.includes("/auth/launch") && !url.includes("/auth/status")) {
        clearSession();
      }
    }
    return Promise.reject(error);
  }
);

export const errMsg = (e) => {
  const d = e?.response?.data?.detail;
  if (d?.errors) return d.errors.join(" ");
  if (typeof d === "string") return d;
  return e?.message || "Something went wrong";
};

/** Authenticated blob download (for exports / samples when auth is on). */
export const downloadFile = async (path, filename) => {
  const res = await http.get(path, { responseType: "blob" });
  const url = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
};

export const api = {
  authLaunch: (token) => http.post("/auth/launch", { token }).then((r) => r.data),
  authMe: () => http.get("/auth/me").then((r) => r.data),
  authStatus: () => http.get("/auth/status").then((r) => r.data),

  listPlans: () => http.get("/plans").then((r) => r.data),
  seed: () => http.post("/seed").then((r) => r.data),
  getAssembly: (id) => http.get(`/plan/${id}/assembly`).then((r) => r.data),
  deletePlan: (id) => http.delete(`/plan/${id}`).then((r) => r.data),
  uploadPlan: (file) => {
    const fd = new FormData();
    fd.append("file", file);
    return http.post("/plan/upload", fd).then((r) => r.data);
  },
  createPlan: (name) => http.post("/plan/create", { name }).then((r) => r.data),
  updatePieces: (id, pieces) => http.put(`/plan/${id}/pieces`, { pieces }).then((r) => r.data),
  getLibrary: () => http.get("/library").then((r) => r.data),
  uploadStep: ({ file, description, type, length_ft, width_ft }) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("description", description);
    fd.append("type", type);
    fd.append("length_ft", length_ft);
    fd.append("width_ft", width_ft);
    return http.post("/library/upload", fd).then((r) => r.data);
  },
  deleteLibrary: (id) => http.delete(`/library/${id}`).then((r) => r.data),
  getMapping: () => http.get("/mapping").then((r) => r.data),
  uploadMapping: (file) => {
    const fd = new FormData();
    fd.append("file", file);
    return http.post("/mapping/upload", fd).then((r) => r.data);
  },
  startExport: (id, filename) => http.post(`/plan/${id}/export`, { filename }).then((r) => r.data),
  exportStatus: (jobId) => http.get(`/export/${jobId}/status`).then((r) => r.data),
  downloadExport: (jobId, filename) =>
    downloadFile(
      `/export/${jobId}/download${filename ? `?filename=${encodeURIComponent(filename)}` : ""}`,
      filename?.endsWith(".step") ? filename : `${filename || "assembly"}.step`
    ),
  downloadSamplePdf: () => downloadFile("/samples/pdf", "sample_plan.pdf"),
  downloadSampleMapping: () => downloadFile("/samples/mapping", "sample_mapping.csv"),
};
