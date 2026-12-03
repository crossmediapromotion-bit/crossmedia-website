import { useEffect, useRef, useState, useMemo } from "react";
import api from "@/lib/api";
import { DistTile, InfluencerTile } from "@/components/dist/ReleaseParts";
import { PhotoCover } from "@/components/creator/CreatorAvatar";
import { useAuth } from "@/context/AuthContext";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Sparkles, ArrowRight, Users, Layers, Radio, ExternalLink, ClipboardList, Mic, MapPin, Music, Megaphone, Gift } from "lucide-react";
import { DraftCard } from "./CampaignDrafts";
import { FreeServicesGrid } from "./FreeServices";
import { NewsStrip } from "./News";
import { displayName, isBusiness } from "@/lib/user";
import { MyLegalConsults } from "@/components/lawyer/MyLegalConsults";

function FreeUsageBar() {
  const [used, setUsed] = useState(0);
  const total = 4;
  useEffect(() => {
    api.get("/free-services/requests").then(r => {
      const usedTypes = new Set((r.data || []).map(x => x.request_type).filter(t => t !== "legal_consultation" && t !== "legal_help"));
      setUsed(usedTypes.size);
    }).catch(() => {});
  }, []);
  const pct = Math.min(100, (used / total) * 100);
  return (
    <div className="mb-3" data-testid="free-usage-bar">
      <div className="flex justify-between items-center text-xs text-slate-500 mb-1">
        <span>You've used <b className="text-slate-900">{used}</b> of {total} free services</span>
      </div>
      <div className="h-1.5 bg-slate-100 rounded-full overflow-hidden">
        <div className="h-full cm-gradient transition-all" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function timeAgo(iso) {
  if (!iso) return "";
  const s = Math.max(1, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  const m = Math.floor(s / 60); if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60); if (h < 24) return `${h}h ago`;
  const d = Math.floor(h / 24); return `${d}d ago`;
}

export default function ArtistHome() {
  const { user } = useAuth();
  const [wallet, setWallet] = useState({ purchased_credits: 0, bonus_credits: 0, total_credits: 0 });
  const [camps, setCamps] = useState([]);
  const [feed, setFeed] = useState([]);
  const [drafts, setDrafts] = useState([]);
  const [editCost, setEditCost] = useState(500);
  const [spotlight, setSpotlight] = useState([]);
  const [talentStatus, setTalentStatus] = useState(null);
  const seenRef = useRef(null);
  const firstLoad = useRef(true);

  const loadDrafts = async () => {
    try {
      const [d, ec] = await Promise.all([
        api.get("/artist/campaign-drafts"),
        api.get("/settings/edit-credit-cost"),
      ]);
      setDrafts(d.data); setEditCost(ec.data.cost);
    } catch {}
  };

  const loadFeed = async () => {
    try {
      const { data } = await api.get("/activity/live-feed");
      const keyOf = (e) => `${e.campaign_id}::${e.delivery_id}::${e.live_link}`;
      if (seenRef.current === null) {
        seenRef.current = new Set(data.map(keyOf));
      } else {
        const newOnes = data.filter(e => !seenRef.current.has(keyOf(e)));
        for (const e of newOnes) {
          seenRef.current.add(keyOf(e));
          if (!firstLoad.current) {
            toast.success(`${e.creator_handle || e.creator_name} just posted for ${e.song_name}`, {
              action: { label: "View", onClick: () => window.open(e.live_link, "_blank") },
              duration: 8000,
            });
          }
        }
      }
      firstLoad.current = false;
      setFeed(data);
    } catch {}
  };

  useEffect(() => {
    api.get("/wallet").then(r => setWallet(r.data));
    api.get("/campaigns").then(r => setCamps(r.data.slice(0, 5)));
    api.get("/artist/talent-spotlight").then(r => setSpotlight(r.data.talents || [])).catch(() => {});
    if (user?.role === "artist" && !isBusiness(user)) api.get("/artist/my-talent-listing").then(r => setTalentStatus(r.data.status)).catch(() => {});
    loadFeed();
    loadDrafts();
    const t = setInterval(loadFeed, 15000);
    return () => clearInterval(t);
  }, []);

  const pendingDrafts = drafts.filter(d => d.status !== "approved");
  const previewDrafts = drafts.slice(0, 3);

  return (
    <div className="p-8">
      <div className="mb-8">
        <div className="text-sm text-slate-500">Welcome back</div>
        <h1 className="text-4xl font-heading font-extrabold text-slate-900" data-testid="welcome-name">{displayName(user)} 👋</h1>
      </div>

      {talentStatus === "under_review" && <div className="mb-6 text-sm text-slate-600" data-testid="talent-under-review-line">Your Talent Directory profile is under review. <Link to="/artist/find-talent#my-profile" className="text-pink-600 font-semibold">See it in Find Talent</Link></div>}
      {talentStatus === "not_listed" && !user?.talent_banner_dismissed && (
        <div className="mb-6 rounded-2xl border border-pink-200 bg-gradient-to-r from-pink-50 to-orange-50 p-5 flex items-start gap-3" data-testid="talent-banner">
          <div className="w-10 h-10 rounded-full cm-gradient flex items-center justify-center shrink-0">
            <Sparkles className="w-5 h-5 text-white" />
          </div>
          <div className="flex-1">
            <div className="font-heading font-bold text-slate-900">Tell us what you do and get listed in the Talent Directory.</div>
            <div className="text-sm text-slate-600 mt-0.5">Singer, lyricist or music director? Other artists on Cross Media can find you for duets, features and songwriting — free.</div>
            <div className="flex gap-2 mt-3 flex-wrap">
              <Link to="/artist/find-talent#my-profile" className="btn-primary text-xs" data-testid="talent-banner-get-listed">Get listed</Link>
              <button onClick={async () => { try { await api.post("/artist/dismiss-talent-banner"); location.reload(); } catch {} }} className="text-xs text-slate-500 hover:underline" data-testid="talent-banner-dismiss">Dismiss</button>
            </div>
          </div>
        </div>
      )}

      <div className="cm-gradient rounded-3xl p-8 mb-8 text-white relative overflow-hidden shadow-xl shadow-pink-500/25" data-testid="wallet-summary">
        <div className="absolute right-4 top-4 opacity-20"><Sparkles className="w-32 h-32" /></div>
        <div className="text-xs font-bold uppercase tracking-widest text-white/80 mb-2">Credit Wallet</div>
        <div className="text-6xl font-heading font-extrabold mb-6 font-mono">{wallet.total_credits.toLocaleString('en-IN')}</div>
        <div className="grid grid-cols-3 gap-6 max-w-lg">
          <div><div className="text-xs text-white/70 mb-1">Credits</div><div className="text-xl font-mono font-bold">{wallet.purchased_credits.toLocaleString('en-IN')}</div></div>
          <div><div className="text-xs text-white/70 mb-1">Referral credits <span className="text-white/90">· not valid on {(wallet.referral_blocked_labels || ["Influencer Marketing", "Pages"]).join(" or ")}</span></div><div className="text-xl font-mono font-bold" data-testid="dashboard-referral-credits">{wallet.bonus_credits.toLocaleString('en-IN')}</div></div>
          <div className="flex items-end"><Link to="/artist/wallet?buy=1" className="bg-white text-pink-600 px-5 py-2 rounded-full font-bold text-sm hover:bg-slate-100" data-testid="dashboard-buy-credits-btn">Buy Credits</Link></div>
        </div>
      </div>

      <MyLegalConsults />

      <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <InfluencerTile />
        <DistTile />
        <Link to="/artist/services?section=pages" className="card p-6" data-testid="quick-pages"><Layers className="w-6 h-6 text-pink-600 mb-3" /><div className="font-heading font-bold text-slate-900">Pages Marketplace</div><div className="text-sm text-slate-500">Meme, edit, lyrical</div></Link>
        <Link to="/artist/services" className="card p-6" data-testid="quick-services"><Sparkles className="w-6 h-6 text-pink-600 mb-3" /><div className="font-heading font-bold text-slate-900">More Services</div><div className="text-sm text-slate-500">AI, UGC, Movie & more</div></Link>
      </div>

      <NewsStrip />

      <div className="mb-6" data-testid="free-services-section">
        <div className="flex items-center gap-3 mb-3">
          <div className="w-9 h-9 rounded-full cm-gradient flex items-center justify-center"><Gift className="w-4 h-4 text-white" /></div>
          <div className="flex-1">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="font-heading font-bold text-lg text-slate-900">Free with Every Account</h3>
              <span className="text-[10px] font-bold uppercase tracking-widest bg-emerald-100 text-emerald-700 rounded-full px-2 py-0.5">100% Free</span>
            </div>
            <div className="text-xs text-slate-500">Distribution, expert talks, media pitching and legal templates — on the house.</div>
          </div>
          <Link to="/artist/free-services" className="text-sm text-pink-600 font-semibold flex items-center gap-1" data-testid="free-services-view-all">Browse all <ArrowRight className="w-3 h-3" /></Link>
        </div>
        <FreeUsageBar />
        <FreeServicesGrid compact />
      </div>

      <Link to="/artist/show-bookings" className="block cm-gradient rounded-3xl p-6 mb-6 text-white relative overflow-hidden shadow-xl shadow-pink-500/25 hover:shadow-2xl transition" data-testid="show-bookings-hero">
        <div className="absolute right-6 top-6 opacity-15"><Megaphone className="w-40 h-40" /></div>
        <div className="relative">
          <span className="inline-block text-[10px] font-bold uppercase tracking-widest bg-white/20 rounded-full px-2 py-0.5 mb-2">NEW</span>
          <h3 className="text-3xl font-heading font-extrabold mb-1">Run Your Ad. Get Show Bookings.</h3>
          <p className="text-white/90 max-w-xl text-sm">We design your "Bookings Open" ad, run it on Instagram & Facebook, and send organiser leads straight to your dashboard.</p>
          <div className="flex flex-wrap gap-2 mt-3">
            {["Weddings", "College Fests", "Corporate", "NRI Shows"].map(t => (
              <span key={t} className="px-2 py-0.5 rounded-full bg-white/15 text-xs font-semibold">{t}</span>
            ))}
          </div>
          <div className="mt-4 inline-flex items-center gap-1 bg-white text-pink-600 px-4 py-2 rounded-full font-bold text-sm">Start My Campaign <ArrowRight className="w-3 h-3" /></div>
        </div>
      </Link>

      {spotlight.length > 0 && (
        <div className="card p-6 mb-6" data-testid="talent-spotlight">
          <div className="flex justify-between items-center mb-4 flex-wrap gap-2">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-full cm-gradient flex items-center justify-center"><Mic className="w-4 h-4 text-white" /></div>
              <div>
                <h3 className="font-heading font-bold text-lg text-slate-900">This week's talent</h3>
                <div className="text-xs text-slate-500">Handpicked singers, lyricists and music directors on Cross Media — refreshes every Monday.</div>
              </div>
            </div>
            <Link to="/artist/find-talent" className="text-sm text-pink-600 font-semibold flex items-center gap-1" data-testid="spotlight-view-all">Browse all <ArrowRight className="w-3 h-3" /></Link>
          </div>
          <div className="grid md:grid-cols-3 gap-4">
            {spotlight.map(t => (
              <Link
                key={t.id}
                to={`/artist/find-talent?category=${encodeURIComponent(t.category)}&talent=${encodeURIComponent(t.id)}`}
                className="rounded-2xl border border-slate-100 overflow-hidden hover:shadow-md transition group"
                data-testid={`spotlight-card-${t.id}`}
              >
                <div className="relative h-36 bg-slate-100">
                  <PhotoCover name={t.name} src={t.photo_url} size={72} className="w-full h-full" testid={`spotlight-photo-${t.id}`} />
                  <span className={`absolute top-2 right-2 text-[10px] font-bold px-2 py-0.5 rounded-full ${t.available ? "bg-emerald-500 text-white" : "bg-slate-800 text-white"}`}>{t.available ? "Available" : "Busy"}</span>
                  <span className="absolute bottom-2 left-2 text-[10px] font-bold px-2 py-0.5 rounded-full bg-black/60 text-white uppercase tracking-wide">{t.category.replace(/_/g, " ")}</span>
                </div>
                <div className="p-3">
                  <div className="font-heading font-bold truncate">{t.name}</div>
                  <div className="text-xs text-slate-500 flex items-center gap-1 mt-0.5">
                    <MapPin className="w-3 h-3" /> {t.city || "—"}
                  </div>
                  {(t.genres || []).length > 0 && <div className="mt-1 text-xs text-slate-600 truncate">{t.genres.slice(0, 3).join(" • ")}</div>}
                  {t.sample_count > 0 && <div className="mt-1 text-[11px] text-slate-400 flex items-center gap-1"><Music className="w-3 h-3" />{t.sample_count} sample{t.sample_count === 1 ? "" : "s"}</div>}
                </div>
              </Link>
            ))}
          </div>
        </div>
      )}

      {/* Campaign Drafts */}
      <div className="card p-6 mb-6" data-testid="campaign-drafts-section">
        <div className="flex justify-between items-center mb-1">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-full bg-pink-100 flex items-center justify-center"><ClipboardList className="w-4 h-4 text-pink-600" /></div>
            <div>
              <h3 className="font-heading font-bold text-lg text-slate-900">Campaign Drafts</h3>
              <div className="text-xs text-slate-500">Review and approve content submitted by influencers for your campaigns.</div>
            </div>
          </div>
          {drafts.length > 3 && (
            <Link to="/artist/campaigns?tab=drafts" className="text-sm text-pink-600 font-semibold flex items-center gap-1" data-testid="drafts-view-all">View All <ArrowRight className="w-3 h-3" /></Link>
          )}
        </div>
        {drafts.length > 0 && (
          <div className="text-xs text-pink-600 font-bold mb-3" data-testid="drafts-count-badge">{pendingDrafts.length} draft{pendingDrafts.length !== 1 ? "s" : ""} awaiting your review</div>
        )}
        {drafts.length === 0 ? (
          <div className="py-8 text-center">
            <div className="font-heading font-bold text-slate-900">No drafts waiting for review</div>
            <div className="text-xs text-slate-500 mt-1">When influencers submit content for your campaigns, their drafts will appear here.</div>
          </div>
        ) : (
          <div className="space-y-3">
            {previewDrafts.map(d => <DraftCard key={d.id} draft={d} editCost={editCost} onChange={loadDrafts} />)}
          </div>
        )}
      </div>

      {/* Live Feed */}
      <div className="card p-6 mb-6" data-testid="live-feed">
        <div className="flex justify-between items-center mb-4">
          <div className="flex items-center gap-3">
            <div className="relative">
              <div className="absolute inset-0 rounded-full cm-gradient animate-ping opacity-40"></div>
              <div className="relative w-9 h-9 rounded-full cm-gradient flex items-center justify-center"><Radio className="w-4 h-4 text-white" /></div>
            </div>
            <div>
              <h3 className="font-heading font-bold text-lg text-slate-900">Live Feed</h3>
              <div className="text-xs text-slate-500">Real-time posts across your active campaigns</div>
            </div>
          </div>
          <div className="flex items-center gap-1.5 text-xs font-bold text-emerald-600"><span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>LIVE</div>
        </div>
        {feed.length === 0 ? (
          <div className="text-sm text-slate-400 py-8 text-center">No creator posts yet. When your campaigns go live, they'll light up here.</div>
        ) : (
          <div className="space-y-2">
            {feed.slice(0, 8).map((e, idx) => (
              <div key={`${e.campaign_id}-${e.delivery_id}`}
                   className="flex items-center gap-3 p-3 rounded-xl border border-slate-100 hover:border-pink-200 hover:bg-pink-50/20 transition"
                   style={{ animation: `fadeInUp 0.4s ease-out ${idx * 0.05}s both` }}
                   data-testid={`feed-item-${e.delivery_id}`}>
                <div className="w-10 h-10 rounded-full bg-gradient-to-br from-pink-500/15 to-orange-500/15 flex items-center justify-center shrink-0">
                  <div className="flex items-end gap-[2px] h-4"><span className="eq-bar"></span><span className="eq-bar"></span><span className="eq-bar"></span></div>
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-sm">
                    <b className="text-slate-900">{e.creator_handle || e.creator_name}</b>
                    <span className="text-slate-500"> posted for </span>
                    <b className="text-slate-900">{e.song_name}</b>
                  </div>
                  <div className="text-xs text-slate-400">{e.status} • {timeAgo(e.date)}</div>
                </div>
                <a href={e.live_link} target="_blank" rel="noreferrer"
                   className="text-xs font-bold text-pink-600 hover:text-orange-500 flex items-center gap-1"
                   data-testid={`feed-open-${e.delivery_id}`}>
                  View Post <ExternalLink className="w-3 h-3" />
                </a>
              </div>
            ))}
          </div>
        )}
        <style>{`@keyframes fadeInUp {from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}`}</style>
      </div>

      <div className="card p-6">
        <div className="flex justify-between items-center mb-4"><h3 className="font-heading font-bold text-lg text-slate-900">Recent Campaigns</h3><Link to="/artist/campaigns" className="text-sm text-pink-600 font-semibold flex items-center gap-1">View all <ArrowRight className="w-3 h-3" /></Link></div>
        {camps.length === 0 && <div className="text-sm text-slate-400 py-6 text-center">No campaigns yet. Open Influencer Marketing to start one.</div>}
        {camps.map(c => (
          <Link to={`/artist/campaigns/${c.id}`} key={c.id} className="flex items-center justify-between py-3 border-b border-slate-100 last:border-0 hover:bg-slate-50 -mx-2 px-2 rounded" data-testid={`campaign-row-${c.id}`}>
            <div><div className="font-heading font-bold text-slate-900">{c.brief?.song_name}</div><div className="text-xs text-slate-500">{c.deliveries?.length} deliveries • {c.total_credits} credits</div></div>
            <span className={`status-badge ${c.status}`}>{c.status.replace(/_/g, " ")}</span>
          </Link>
        ))}
      </div>
    </div>
  );
}
