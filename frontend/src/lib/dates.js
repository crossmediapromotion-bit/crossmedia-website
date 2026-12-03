const D = { day: "numeric", month: "short", year: "numeric" };
const T = { hour: "2-digit", minute: "2-digit", hour12: false };

const toDate = (v) => {
  if (!v) return null;
  if (v instanceof Date) return v;
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(v));
  const d = m ? new Date(+m[1], +m[2] - 1, +m[3]) : new Date(v);
  return isNaN(d) ? null : d;
};

export const fmtDate = (v) => { const d = toDate(v); return d ? d.toLocaleDateString("en-GB", D) : ""; };
export const fmtDateTime = (v) => { const d = toDate(v); return d ? d.toLocaleString("en-GB", { ...D, ...T }) : ""; };

const DATE_KEYS = ["day", "month", "year", "weekday", "hour", "minute", "second", "dateStyle", "timeStyle", "era"];
const bare = (o) => !o || !DATE_KEYS.some(k => k in o);

// Every bare date display in the app is written with the month in letters (6 Nov 2026) so it cannot be misread as DD/MM or MM/DD.
export function installDateFormat() {
  const ds = Date.prototype.toLocaleDateString, ls = Date.prototype.toLocaleString;
  Date.prototype.toLocaleDateString = function (loc, o) { return bare(o) ? ds.call(this, "en-GB", { ...(o || {}), ...D }) : ds.call(this, loc, o); };
  Date.prototype.toLocaleString = function (loc, o) { return bare(o) ? ls.call(this, "en-GB", { ...(o || {}), ...D, ...T }) : ls.call(this, loc, o); };
}
