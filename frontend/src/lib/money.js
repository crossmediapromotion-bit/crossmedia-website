export const CUR_BY_COUNTRY = { IN: "INR", AE: "AED", GB: "GBP", US: "USD", CA: "CAD", AU: "AUD", NZ: "NZD" };
const SYM = { INR: "₹", AED: "AED ", GBP: "£", USD: "$", CAD: "CA$", AUD: "A$", NZD: "NZ$" };

export const fmtMoney = (amt, cur = "INR") => `${SYM[cur] ?? `${cur} `}${Math.round(Number(amt) || 0).toLocaleString(cur === "INR" ? "en-IN" : "en-US")}`;
export const toLocal = (inr, cur, rates) => (cur === "INR" ? inr : inr * ((rates || {})[cur] || 1));
export const fmtDate = (s) => (s ? new Date(s).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "—");
