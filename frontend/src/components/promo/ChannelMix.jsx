import { Link } from "react-router-dom";

const n = (x) => Number(x || 0).toLocaleString("en-IN");
const plural = (k, one, many) => `${k} ${k === 1 ? one : many}`;
const NOUN1 = { reels: "reel", shorts: "short", posts: "post" };

export function cartMix(lines, pages) {
  const rows = {};
  lines.forEach(l => {
    const p = l.platform || "Instagram";
    const r = rows[p] = rows[p] || { platform: p, noun: p === "Instagram" ? "reels" : p === "YouTube" ? "shorts" : "posts", creators: new Set(), count: 0, credits: 0 };
    r.creators.add(l.inf.id); r.count += 1; r.credits += l.credits || 0;
  });
  const out = Object.values(rows).map(r => ({ ...r, creators: r.creators.size })).sort((a, b) => (a.platform !== "Instagram") - (b.platform !== "Instagram") || a.platform.localeCompare(b.platform));
  const pg = pages.length ? { bundles: pages.length, pages: pages.reduce((s, p) => s + (p.num_pages || 0), 0), credits: pages.reduce((s, p) => s + (p.credits || 0), 0) } : null;
  return { creators: new Set(lines.map(l => l.inf.id)).size, promos: lines.length, rows: out, pages: pg };
}

function Row({ label, mid, right, testid }) {
  return (
    <div className="grid grid-cols-[1fr_auto] md:grid-cols-[8rem_1fr_auto] gap-x-4 gap-y-0.5 py-2 text-sm" data-testid={testid}>
      <span className="font-semibold text-slate-900">{label}</span>
      <span className="text-slate-500 col-span-2 md:col-span-1 order-3 md:order-none">{mid}</span>
      <span className="font-mono font-bold text-slate-900 text-right">{right}</span>
    </div>
  );
}

export function ChannelMix({ mix, total, balance, progress = false, returnTo, short: shortBy = null }) {
  if (!mix) return null;
  const after = balance != null ? balance - total : null;
  const short = shortBy != null ? shortBy > 0 : after != null && after < 0;
  const missing = shortBy != null ? shortBy : -after;
  const deliverable = (r) => plural(r.count, NOUN1[r.noun] || r.noun, r.noun);
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5" data-testid="channel-mix">
      <div className="font-heading font-extrabold text-lg text-slate-900" data-testid="channel-mix-headline">
        {mix.creators ? `${plural(mix.creators, "influencer", "influencers")} · ${plural(mix.promos, "promo", "promos")}` : mix.pages ? plural(mix.pages.bundles, "page bundle", "page bundles") : "Your order"}
      </div>
      <div className="divide-y divide-[#EDEDF0] mt-2">
        {mix.rows.map(r => (
          <Row key={r.platform} testid={`mix-row-${r.platform}`} label={r.platform}
            mid={progress ? `${r.posted} of ${r.count} posted` : `${plural(r.creators, "creator", "creators")} · ${deliverable(r)}`}
            right={progress ? `${n(r.credits)} credits` : `${n(r.credits)} credits`} />
        ))}
        {mix.pages && <Row testid="mix-row-pages" label="Pages"
          mid={progress ? (mix.pages.pages ? `${mix.pages.posted} of ${mix.pages.pages} pages posted` : `${mix.pages.bundles_posted || 0} of ${plural(mix.pages.bundles, "bundle", "bundles")} posted`) : mix.pages.pages ? `${plural(mix.pages.bundles, "bundle", "bundles")} · ${plural(mix.pages.pages, "page", "pages")}` : plural(mix.pages.bundles, "bundle", "bundles")}
          right={`${n(mix.pages.credits)} credits`} />}
      </div>
      <div className="border-t-2 border-slate-900 mt-1 pt-3 space-y-1.5">
        <div className="flex justify-between font-bold text-slate-900"><span>Total</span><span className="font-mono cm-gradient-text text-xl" data-testid="mix-total">{n(total)} credits</span></div>
        {after != null && !short && <div className="flex justify-between text-sm text-slate-600"><span>Your balance after this</span><span className="font-mono font-semibold" data-testid="mix-balance-after">{n(after)} credits</span></div>}
        {short && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-amber-50 border border-amber-200 p-3 mt-2" data-testid="mix-shortfall">
            <span className="text-sm text-amber-900">You are <b className="font-mono">{n(missing)} credits</b> short.{shortBy != null && after >= 0 ? " Referral credits cannot be used for Influencer Marketing or Pages, so only purchased credits count here." : ` Your balance is ${n(balance)} credits.`}</span>
            <Link to="/artist/buy-credits" onClick={() => returnTo?.()} className="btn-primary text-xs" data-testid="mix-add-credits">Add Credits</Link>
          </div>
        )}
      </div>
    </div>
  );
}
