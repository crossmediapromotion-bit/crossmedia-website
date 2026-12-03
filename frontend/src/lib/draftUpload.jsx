import api from "@/lib/api";

export const DRAFT_EXT = ["mp4", "mov", "m4v", "webm", "mkv", "avi", "3gp", "pdf", "doc", "docx", "jpg", "jpeg", "png", "heic"];
export const DRAFT_ACCEPT_ATTR = ".mp4,.mov,.m4v,.webm,.mkv,.avi,.3gp,.pdf,.doc,.docx,.jpg,.jpeg,.png,.heic,video/*,image/heic";
export const DRAFT_LIMIT = 250 * 1024 * 1024;
const LIST = "MP4, MOV, M4V, WEBM, MKV, AVI, 3GP, PDF, DOC, DOCX, JPG, PNG and HEIC";

export const humanSize = (n) => (n >= 1024 ** 3 ? `${(n / 1024 ** 3).toFixed(1)} GB` : `${Math.max(1, Math.round(n / 1024 ** 2))} MB`);

const logReject = (file, reason) => api.post("/uploads/rejected", { file_name: file.name, size: file.size, reason }).catch(() => {});

// Checks the file in the browser first, then uploads with progress. Throws an Error with a message fit to show the person.
export async function uploadDraftMedia(file, path, onProgress) {
  const ext = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
  if (!DRAFT_EXT.includes(ext)) { logReject(file, "bad_format"); throw new Error(`We accept ${LIST}. This file is ${ext ? `.${ext}` : "not a recognised type"}.`); }
  if (file.size > DRAFT_LIMIT) { logReject(file, "too_large"); throw new Error(`This file is ${humanSize(file.size)}. The limit is ${humanSize(DRAFT_LIMIT)}.`); }
  const fd = new FormData();
  fd.append("file", file);
  const started = Date.now();
  try {
    const { data } = await api.post(path, fd, {
      headers: { "Content-Type": "multipart/form-data" }, timeout: 0,
      onUploadProgress: (e) => {
        if (!e.total || !onProgress) return;
        const pct = Math.min(99, Math.round((e.loaded / e.total) * 100));
        const rate = e.loaded / Math.max(1, (Date.now() - started) / 1000);
        onProgress({ pct, secondsLeft: rate > 0 ? Math.round((e.total - e.loaded) / rate) : null });
      },
    });
    onProgress && onProgress({ pct: 100, secondsLeft: 0 });
    return data;
  } catch (e) {
    const detail = e.response?.data?.detail;
    if (detail) throw new Error(typeof detail === "string" ? detail : "The upload was refused. Nothing was submitted.");
    if (!e.response) throw new Error("The upload stopped because the connection dropped. Nothing was submitted — please try again on a steadier connection.");
    throw new Error(`The upload was refused by the server (error ${e.response.status}). Nothing was submitted.`);
  }
}

export function ProgressLine({ p, testid = "upload-progress" }) {
  if (!p) return null;
  const left = p.secondsLeft === null ? "" : p.secondsLeft > 90 ? ` · about ${Math.round(p.secondsLeft / 60)} min left` : ` · about ${p.secondsLeft}s left`;
  return (
    <div className="mt-2" data-testid={testid}>
      <div className="h-2 rounded-full bg-slate-100 overflow-hidden"><div className="h-full bg-pink-600 transition-[width]" style={{ width: `${p.pct}%` }} /></div>
      <div className="text-xs text-slate-500 mt-1 tabular-nums">{p.pct < 100 ? `Uploading ${p.pct}%${left}` : "Saving…"}</div>
    </div>
  );
}
