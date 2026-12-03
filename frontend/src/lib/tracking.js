// Captures UTM params from URL and persists in sessionStorage for later use.
const UTM_KEYS = ["utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term"];
const STORAGE_KEY = "cm_utm";

export function captureUTM() {
  try {
    const params = new URLSearchParams(window.location.search);
    const found = {};
    UTM_KEYS.forEach(k => {
      const v = params.get(k);
      if (v) found[k.replace("utm_", "")] = v;
    });
    if (Object.keys(found).length) {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(found));
    }
  } catch {}
}

export function getUTM() {
  try {
    return JSON.parse(sessionStorage.getItem(STORAGE_KEY) || "{}");
  } catch {
    return {};
  }
}

export function getReferrer() {
  try {
    return document.referrer || "";
  } catch {
    return "";
  }
}

export function getPageUrl() {
  try {
    return window.location.pathname + window.location.search;
  } catch {
    return "";
  }
}

// ---- Anonymous visitor analytics (hero visitor pill) ----
const VID_KEY = "cm_vid";
let lastPing = 0;

export function getVisitorId() {
  try {
    let v = localStorage.getItem(VID_KEY);
    if (!v) {
      v = (crypto.randomUUID ? crypto.randomUUID() : `v${Date.now()}${Math.random().toString(36).slice(2)}`);
      localStorage.setItem(VID_KEY, v);
    }
    return v;
  } catch {
    return "";
  }
}

export async function pingVisit(path) {
  const now = Date.now();
  if (now - lastPing < 20000) return; // max one ping per 20s
  lastPing = now;
  try {
    const base = process.env.REACT_APP_BACKEND_URL;
    await fetch(`${base}/api/public/track-visit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ visitor_id: getVisitorId(), path }),
      keepalive: true,
    });
  } catch {}
}
