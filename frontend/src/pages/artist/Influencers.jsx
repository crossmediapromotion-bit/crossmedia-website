import { useEffect, useState, useCallback } from "react";
import api from "@/lib/api";
import { fmtK } from "@/lib/counts";
import { toast } from "sonner";
import { Check, MapPin, Loader2 } from "lucide-react";
import { useCart } from "@/lib/cart";
import { CreatorAvatar } from "@/components/creator/CreatorAvatar";
import { ChannelPicker } from "@/components/promo/ChannelPicker";
import { CartButton, MinInfluencerHint } from "@/components/CartButton";
import { Link, useSearchParams } from "react-router-dom";
import { ReplaceBanner } from "@/components/promo/CampaignCreators";
import { ReplaceConfirm } from "@/components/promo/ReplaceConfirm";
import { CONTENT } from "@/components/signup/SignupFields";
import { CartSummaryBar } from "@/components/promo/CartSummaryBar";
import { InstagramLink } from "@/components/InstagramLink";

const updatedAgo = (iso) => {
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);
  const months = Math.floor(days / 30);
  if (months >= 6) return `Last updated ${months} months ago`;
  if (days < 1) return "Updated today";
  if (days < 60) return `Updated ${days} day${days === 1 ? "" : "s"} ago`;
  return `Updated ${months} months ago`;
};

const PAGE_SIZE = 24;

const viewsAge = (iso) => {
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);
  if (days > 90) return { text: `Last updated ${Math.floor(days / 30)} months ago`, stale: true };
  return { text: days < 1 ? "updated today" : `updated ${days} day${days === 1 ? "" : "s"} ago`, stale: false };
};

function AvgViews({ i }) {
  if (!i.avg_views_band) return <div><div className="text-xs text-slate-500">Average views</div><div className="text-sm text-slate-400 mt-1" data-testid={`inf-avg-views-${i.id}`}>Being updated</div></div>;
  const age = i.avg_views_updated_at ? viewsAge(i.avg_views_updated_at) : null;
  return (
    <div>
      <div className="text-xs text-slate-500">Average views</div>
      <div className="font-mono font-bold text-lg text-slate-900" data-testid={`inf-avg-views-${i.id}`}>{i.avg_views_band}</div>
      <div className={`text-[10px] ${age?.stale ? "text-amber-700 font-semibold" : "text-slate-400"}`} data-testid={`inf-avg-views-age-${i.id}`}>{age ? (age.stale ? `average views · ${age.text}` : `average views · ${age.text}`) : "average views"}</div>
    </div>
  );
}

export default function Influencers({ embedded = false }) {
  const [qs] = useSearchParams();
  const replace = qs.get("replace");
  const slot = qs.get("slot");
  const [pick, setPick] = useState(null);
  const [list, setList] = useState([]);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [gender, setGender] = useState("all");
  const [category, setCategory] = useState("all");
  const [followers, setFollowers] = useState("all");
  const [location, setLocation] = useState("all");
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const { cart, save } = useCart();

  const load = useCallback(async (targetPage = 1, append = false) => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page: targetPage, limit: PAGE_SIZE });
      if (gender !== "all") params.set("gender", gender);
      if (category !== "all") params.set("category", category);
      if (followers !== "all") params.set("followers", followers);
      if (location !== "all") params.set("location", location);
      if (debouncedSearch) params.set("search", debouncedSearch);
      const { data } = await api.get(`/influencers?${params.toString()}`);
      const items = data.items || data;   // backwards-compat
      setList(append ? prev => [...prev, ...items] : items);
      setTotal(data.total ?? items.length);
      setHasMore(!!data.has_more);
      setPage(targetPage);
    } finally { setLoading(false); }
  }, [gender, followers, location, debouncedSearch, category]);

  // Debounce search
  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(search), 300);
    return () => clearTimeout(t);
  }, [search]);
  // Reload when filters change
  useEffect(() => { load(1, false); }, [load]);

  const inCart = (id) => cart.influencers.includes(id);
  const toggle = (id) => {
    const next = inCart(id) ? cart.influencers.filter(x => x !== id) : [...cart.influencers, id];
    const channels = { ...(cart.channels || {}) };
    if (inCart(id)) { delete channels[id]; }
    save({ ...cart, influencers: next, channels });
    toast.success(inCart(id) ? "Removed from cart" : "Added to cart");
  };

  return (
    <div className={embedded ? "" : "p-8"}>
      <div className="flex items-start justify-between gap-4 flex-wrap mb-6">
        <div>
          <h1 className={`${embedded ? "text-2xl" : "text-3xl"} font-heading font-extrabold text-slate-900`}>Influencer Marketing</h1>
          <p className="text-slate-500 text-sm" data-testid="influencer-intro">Social media creators who post reels and content for your campaign. <span className="text-slate-400" data-testid="influencer-total">{total.toLocaleString('en-IN')} total</span></p>
          <Link to="/artist/find-talent" className="text-xs font-semibold text-pink-600 hover:underline mt-1 inline-block" data-testid="influencer-crosslink">Looking for a singer, lyricist or music director instead? → Find Talent</Link>
        </div>
        <div className="flex flex-col items-end gap-1">
          {!embedded && !replace && <CartButton />}
          {!replace && <MinInfluencerHint count={cart.influencers.length} />}
        </div>
      </div>
      {replace && <ReplaceBanner cid={replace} slot={slot} />}
      {replace && pick && <ReplaceConfirm cid={replace} slot={slot} inf={pick} onClose={() => setPick(null)} />}

      <div className="card p-4 mb-6 space-y-3">
        <input placeholder="Search creators…" className="input-field" value={search} onChange={e => setSearch(e.target.value)} data-testid="influencer-search" />
        <div className="flex flex-wrap gap-2">
          <span className="text-xs font-bold text-slate-400 self-center">GENDER</span>
          {["all", "Male", "Female"].map(g => <button key={g} onClick={() => setGender(g)} className={`chip ${gender === g ? 'active' : ''}`} data-testid={`filter-gender-${g}`}>{g}</button>)}
          <select className="input-field !w-44 text-sm" value={category} onChange={e => setCategory(e.target.value)} data-testid="filter-category"><option value="all">All content types</option>{CONTENT.map(c => <option key={c}>{c}</option>)}</select>
        </div>
        <div className="flex flex-wrap gap-2">
          <span className="text-xs font-bold text-slate-400 self-center">FOLLOWERS</span>
          {[["all", "All"], ["10k-50k", "10K–50K"], ["50k-100k", "50K–100K"], ["100k-500k", "100K–500K"], ["500k-1m", "500K–1M"], ["1m+", "1M+"]].map(([v, l]) =>
            <button key={v} onClick={() => setFollowers(v)} className={`chip ${followers === v ? 'active' : ''}`} data-testid={`filter-followers-${v}`}>{l}</button>)}
        </div>
        <div className="flex flex-wrap gap-2">
          <span className="text-xs font-bold text-slate-400 self-center">LOCATION</span>
          {["all", "Mumbai", "Delhi", "Chandigarh", "Punjab", "Bangalore", "Hyderabad", "Pan India"].map(l =>
            <button key={l} onClick={() => setLocation(l)} className={`chip ${location === l ? 'active' : ''}`} data-testid={`filter-location-${l}`}>{l}</button>)}
        </div>
      </div>

      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {list.map(i => (
          <div key={i.id} className="card p-5" data-testid={`influencer-card-${i.id}`}>
            <div className="flex items-start gap-3 mb-3">
              <CreatorAvatar name={i.name} src={i.photo_url || i.profile_image} size={56} testid={`inf-avatar-${i.id}`} />
              <div className="flex-1 min-w-0">
                <a href={i.profile_url || (i.handle ? `https://instagram.com/${i.handle}` : "#")} target="_blank" rel="noreferrer" className="font-heading font-bold text-slate-900 truncate hover:text-pink-600 block" data-testid={`influencer-name-${i.id}`}>{i.name}</a>
                {i.availability === "busy" && <span className="text-[10px] font-bold uppercase bg-amber-100 text-amber-800 rounded-full px-2 py-0.5" data-testid={`inf-busy-${i.id}`}>Busy</span>}
                <div className="text-xs text-slate-500 truncate flex items-center gap-1.5"><InstagramLink handle={i.handle || i.username} size={18} showHandle testid={`influencer-ig-${i.id}`} /></div>
              </div>
              {i.verification_status === "verified" && <div className="badge-accent text-xs">Verified</div>}
            </div>
            <div className="grid grid-cols-2 gap-2 text-center mb-1 pt-3">
              <div><div className="text-xs text-slate-500">Followers</div><div className="font-mono font-bold text-lg text-slate-900" data-testid={`inf-followers-${i.id}`}>{i.followers ? fmtK(i.followers) : <span className="font-sans font-normal text-sm text-slate-400">Being updated</span>}</div>{i.followers_updated_at && <div className="text-[10px] text-slate-400" data-testid={`inf-updated-${i.id}`}>{updatedAgo(i.followers_updated_at)}</div>}</div>
              <AvgViews i={i} />
            </div>
            <div className="text-center text-xs text-slate-500 mb-3 pb-3 border-b border-slate-100" data-testid={`inf-posts-${i.id}`}>Posts: {i.posts != null ? <b className="font-mono text-slate-700">{i.posts}</b> : <span className="text-slate-400">Being updated</span>}</div>
            <div className="flex items-center gap-2 text-xs text-slate-500 mb-3"><MapPin className="w-3 h-3" /><span data-testid={`inf-location-${i.id}`}>{i.location || <span className="text-slate-400">Location being updated</span>}</span> • <span data-testid={`inf-category-${i.id}`}>{i.primary_category || <span className="text-slate-400">Category being updated</span>}</span></div>
            {!replace && <ChannelPicker inf={i} cart={cart} save={save} />}
            <div className="flex items-center justify-between">
              <div><div className="text-xs text-slate-400">{(i.channel_prices || []).length > 1 ? "Instagram rate" : "Rate"}</div><div className="text-lg cm-gradient-text font-mono font-extrabold" data-testid={`inf-rate-${i.id}`}>{i.credit_price != null ? `${i.credit_price.toLocaleString('en-IN')} credits` : "—"}</div></div>
              {replace ? (
                <button onClick={() => setPick(i)} className="btn-primary text-xs" data-testid={`replace-pick-${i.id}`}>Choose as replacement</button>
              ) : inCart(i.id) ? (
                <div className="flex flex-col items-end gap-1">
                  <span className="btn-dark text-xs cursor-default opacity-90" aria-disabled="true" data-testid={`added-influencer-${i.id}`}><Check className="w-3 h-3" />Added</span>
                  <button onClick={() => toggle(i.id)} className="text-[11px] font-semibold text-slate-500 hover:text-red-600 underline" data-testid={`remove-influencer-${i.id}`}>Remove from cart</button>
                </div>
              ) : (
              <button onClick={() => toggle(i.id)} className="btn-primary text-xs" data-testid={`add-influencer-${i.id}`}>Add to Campaign</button>)}
            </div>
          </div>
        ))}
      </div>

      {list.length === 0 && !loading && <div className="text-center py-16 text-slate-400">No influencers match your filters</div>}

      {hasMore && (
        <div className="text-center mt-8">
          <button
            className="btn-outline"
            onClick={() => load(page + 1, true)}
            disabled={loading}
            data-testid="load-more-btn"
          >
            {loading ? <><Loader2 className="w-4 h-4 animate-spin" /> Loading…</> : `Load more (${(total - list.length).toLocaleString('en-IN')} left)`}
          </button>
        </div>
      )}

      {loading && list.length === 0 && <div className="text-center py-16 text-slate-400"><Loader2 className="w-6 h-6 animate-spin inline" /></div>}
      {!replace && <CartSummaryBar />}
    </div>
  );
}
