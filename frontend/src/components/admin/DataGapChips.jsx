const own = (u) => typeof u === "string" && u.startsWith("/api/files/");

export const GAPS = [
  { key: "photo", label: "No photo yet", test: i => !own(i.photo_url || i.profile_image) },
  { key: "rate", label: "Rate not set", test: i => !(i.cost_inr > 0) },
  { key: "followers", label: "Followers not set", test: i => i.followers == null || !!i.followers_unconfirmed },
  { key: "gender", label: "Gender not set", test: i => !i.gender },
  { key: "location", label: "Location not set", test: i => !i.location },
  { key: "category", label: "Content type not set", test: i => !i.primary_category },
  { key: "unconfirmed", label: "Not yet confirmed", test: i => !!(i.rate_unconfirmed || i.followers_unconfirmed || i.profile_unconfirmed) },
];

export const applyGaps = (rows, active) => {
  const tests = GAPS.filter(g => active.includes(g.key)).map(g => g.test);
  return tests.length ? rows.filter(i => tests.every(t => t(i))) : rows;
};

const weekStart = () => {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return d;
};

// One line, Monday–Sunday. Always shows what is still incomplete.
export function WeekLine({ list }) {
  const since = weekStart();
  const done = list.filter(i => !i.rate_unconfirmed && !i.followers_unconfirmed && i.rate_confirmed_at && new Date(i.rate_confirmed_at) >= since).length;
  const left = list.filter(i => GAPS.some(g => g.test(i))).length;
  return (
    <div className="text-sm text-slate-700 mb-3" data-testid="week-progress-line">
      This week: <b data-testid="week-confirmed">{done}</b> creators confirmed · <b data-testid="week-incomplete">{left}</b> still incomplete
    </div>
  );
}

export function DataGapChips({ list, active, onChange }) {
  const toggle = (k) => onChange(active.includes(k) ? active.filter(x => x !== k) : [...active, k]);
  return (
    <div className="flex flex-wrap items-center gap-2 mb-4" data-testid="data-gap-chips">
      {GAPS.map(g => {
        const on = active.includes(g.key);
        return (
          <button key={g.key} type="button" onClick={() => toggle(g.key)} data-testid={`gap-chip-${g.key}`}
            className={`px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors ${on ? "bg-pink-600 text-white border-pink-600" : "bg-white text-slate-700 border-[#EDEDF0] hover:border-pink-300"}`}>
            {g.label} (<span data-testid={`gap-count-${g.key}`}>{list.filter(g.test).length}</span>)
          </button>
        );
      })}
      {active.length > 0 && <button type="button" onClick={() => onChange([])} className="text-xs text-slate-500 underline" data-testid="gap-chips-clear">Clear</button>}
    </div>
  );
}
