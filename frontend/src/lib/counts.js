// Stored values are always the full number; K/M is only how we type and show it.
const trim = (s) => s.replace(/\.0$/, "");

export const fmtK = (n) => {
  if (n === null || n === undefined || n === "") return "—";
  if (typeof n === "string" && !/^\d+(\.\d+)?$/.test(n)) return n;
  const v = Number(n);
  if (v < 1000) return String(Math.round(v));
  if (v < 10000) return `${trim((v / 1000).toFixed(1))}K`;
  if (v < 999500) return `${Math.round(v / 1000)}K`;
  return `${trim((v / 1e6).toFixed(1))}M`;
};

export const fmtIndian = (n) => Number(n).toLocaleString("en-IN");

// Text typed in thousands -> full number. Returns { raw, error }.
export const parseK = (text) => {
  const s = String(text ?? "").trim();
  if (!s) return { raw: null, error: "" };
  if (!/^\d+(\.\d*)?$/.test(s)) return { raw: NaN, error: "Numbers only — no letters, spaces or symbols. Type 25 for 25K." };
  return { raw: Math.round(parseFloat(s) * 1000), error: "" };
};

export const toKText = (raw) => (raw === null || raw === undefined || raw === "" ? "" : String(Number(raw) / 1000));
