import { useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { toast } from "sonner";
import { Copy, Mail, MessageCircle, Instagram, Link2, Users, ShoppingBag, Coins } from "lucide-react";
import api from "@/lib/api";
import { inviteLink } from "@/lib/referral";

const GRAD = "bg-gradient-to-r from-pink-600 to-orange-500";

const copy = async (text, msg = "Copied") => {
  try { await navigator.clipboard.writeText(text); toast.success(msg); } catch { toast.error("Could not copy. Please copy it manually."); }
};

const Stat = ({ icon: Icon, label, value, testid, highlight }) => (
  <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5" data-testid={testid}>
    <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-500"><Icon className="w-4 h-4" />{label}</div>
    <div className={`mt-2 text-3xl font-heading font-extrabold ${highlight ? `${GRAD} bg-clip-text text-transparent` : "text-slate-900"}`} data-testid={`${testid}-value`}>{value}</div>
  </div>
);

function ShareBar({ code, settings }) {
  const link = inviteLink(code);
  const message = () => settings.new_user_credits > 0 ? `Join me on Cross Media and get ${settings.new_user_credits} free credits to promote your music. Sign up with my code ${code}: ${inviteLink(code)}` : `Join me on Cross Media to promote your music. Sign up with my code ${code}: ${inviteLink(code)}`;
  const open = (url) => window.open(url, "_blank", "noopener,noreferrer");
  const btn = "inline-flex items-center gap-2 px-4 py-2.5 rounded-full border border-[#EDEDF0] bg-white text-sm font-semibold text-slate-700 hover:border-pink-300 transition-colors";
  return (
    <div className="flex flex-wrap gap-2" data-testid="refer-share-bar">
      <button type="button" onClick={() => open(`https://wa.me/?text=${encodeURIComponent(message())}`)} className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-[#25D366] text-white text-sm font-bold hover:opacity-90 transition-opacity" data-testid="refer-share-whatsapp"><MessageCircle className="w-4 h-4" />Share on WhatsApp</button>
      <button type="button" onClick={async () => { await copy(message(), "Message copied. Paste it into your Instagram DM."); open("https://www.instagram.com/direct/inbox/"); }} className={btn} data-testid="refer-share-instagram"><Instagram className="w-4 h-4" />Instagram DM</button>
      <button type="button" onClick={() => { window.location.href = `mailto:?subject=${encodeURIComponent("Join me on Cross Media")}&body=${encodeURIComponent(message())}`; }} className={btn} data-testid="refer-share-email"><Mail className="w-4 h-4" />Email</button>
      <button type="button" onClick={() => open(`https://twitter.com/intent/tweet?text=${encodeURIComponent(message())}`)} className={btn} data-testid="refer-share-x"><span className="font-black">X</span></button>
      <button type="button" onClick={() => copy(link, "Link copied")} className={btn} data-testid="refer-share-copy"><Link2 className="w-4 h-4" />Copy link</button>
    </div>
  );
}

function ReferralList({ rows }) {
  if (!rows.length) return <div className="rounded-2xl border border-dashed border-[#EDEDF0] bg-white p-10 text-center text-sm text-slate-500" data-testid="refer-empty">No referrals yet. Share your link and they'll show up here.</div>;
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white overflow-x-auto">
      <table className="w-full text-sm" data-testid="refer-list">
        <thead><tr className="text-left text-xs uppercase tracking-wider text-slate-500 border-b border-[#EDEDF0]"><th className="px-5 py-3">Name</th><th className="px-5 py-3">Signed up</th><th className="px-5 py-3">Status</th></tr></thead>
        <tbody>
          {rows.map(r => (
            <tr key={r.id} className="border-b border-[#EDEDF0] last:border-0" data-testid={`refer-row-${r.id}`}>
              <td className="px-5 py-3 font-semibold text-slate-900">{r.first_name}</td>
              <td className="px-5 py-3 text-slate-600">{new Date(r.signed_up_at).toLocaleDateString()}</td>
              <td className="px-5 py-3"><span className={`px-2.5 py-1 rounded-full text-xs font-bold ${r.status === "Earned" ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-600"}`}>{r.status}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function ReferEarn() {
  const [d, setD] = useState(null);
  useEffect(() => { api.get("/referrals/me").then(r => setD(r.data)).catch(() => toast.error("Could not load your referrals")); }, []);
  if (!d) return <div className="text-slate-400 p-6" data-testid="refer-loading">Loading…</div>;
  const { code, settings: s, stats } = d;
  const link = inviteLink(code);
  return (
    <div className="space-y-6 max-w-5xl" data-testid="refer-page">
      <div>
        <h1 className="text-3xl font-heading font-extrabold text-slate-900">Refer &amp; Earn</h1>
        <p className="text-slate-600 mt-1" data-testid="refer-headline">Earn {s.referrer_credits} credits for every friend who joins and buys credits. Referral credits work on every service except {(d.blocked_labels || ["Influencer Marketing", "Pages"]).join(" and ")}.</p>
        {s.new_user_credits > 0 && <p className="text-slate-600" data-testid="refer-friend-line">Your friend gets {s.new_user_credits} credits when they join.</p>}
        {!s.enabled && <p className="mt-2 text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-xl px-3 py-2" data-testid="refer-paused">The referral program is paused right now. New sign-ups with your code won't earn credits until it's back on.</p>}
      </div>
      <div className="rounded-2xl border border-[#EDEDF0] bg-white p-6 grid md:grid-cols-[1fr_auto] gap-6 items-center">
        <div className="space-y-4 min-w-0">
          <div>
            <div className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-1">Your code</div>
            <div className="font-mono text-xl font-bold tracking-widest text-slate-900" data-testid="refer-code">{code}</div>
          </div>
          <div>
            <div className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-1">Your invite link</div>
            <div className="flex gap-2">
              <input readOnly value={link} className="input-field flex-1 min-w-0 font-mono text-sm" onFocus={e => e.target.select()} data-testid="refer-link" />
              <button type="button" onClick={() => copy(link, "Link copied")} className={`inline-flex items-center gap-2 px-5 rounded-xl text-white text-sm font-bold ${GRAD} hover:opacity-90 transition-opacity`} data-testid="refer-copy-btn"><Copy className="w-4 h-4" />Copy</button>
            </div>
          </div>
          <ShareBar code={code} settings={s} />
        </div>
        <div className="justify-self-center p-3 rounded-2xl border border-[#EDEDF0] bg-white" data-testid="refer-qr"><QRCodeSVG value={link} size={132} /></div>
      </div>
      <div className="grid sm:grid-cols-3 gap-4">
        <Stat icon={Users} label="People signed up" value={stats.signed_up} testid="refer-stat-signed-up" />
        <Stat icon={ShoppingBag} label="People who have bought" value={stats.bought} testid="refer-stat-bought" />
        <Stat icon={Coins} label="Credits earned" value={stats.credits_earned} testid="refer-stat-credits" highlight />
      </div>
      <div>
        <h2 className="font-heading font-bold text-slate-900 mb-3 text-base md:text-lg">Your referrals</h2>
        <ReferralList rows={d.referrals} />
      </div>
    </div>
  );
}
