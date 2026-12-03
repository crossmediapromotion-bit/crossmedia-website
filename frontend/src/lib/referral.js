const COOKIE = "cm_ref";
const CODE_RE = /^[A-Z0-9]{4,12}$/;

export function getRefCookie() {
  const m = document.cookie.match(/(?:^|;\s*)cm_ref=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

export function captureRef() {
  const code = (new URLSearchParams(window.location.search).get("ref") || "").trim().toUpperCase();
  if (CODE_RE.test(code)) {
    document.cookie = `${COOKIE}=${encodeURIComponent(code)}; max-age=${30 * 24 * 3600}; path=/; SameSite=Lax${window.location.protocol === "https:" ? "; Secure" : ""}`;
  }
}

export function deviceId() {
  try {
    let d = localStorage.getItem("cm_device");
    if (!d) { d = (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`).replace(/-/g, ""); localStorage.setItem("cm_device", d); }
    return d;
  } catch { return ""; }
}

export const inviteLink = (code) => `${window.location.origin}/signup?ref=${code}`;
