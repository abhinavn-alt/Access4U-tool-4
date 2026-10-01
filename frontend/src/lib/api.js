import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;
export const FILE_BASE = BACKEND_URL;

const http = axios.create({ baseURL: API });

export const api = {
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
  exportDownloadUrl: (jobId, filename) =>
    `${API}/export/${jobId}/download${filename ? `?filename=${encodeURIComponent(filename)}` : ""}`,
  samplePdfUrl: `${API}/samples/pdf`,
  sampleMappingUrl: `${API}/samples/mapping`,
};
