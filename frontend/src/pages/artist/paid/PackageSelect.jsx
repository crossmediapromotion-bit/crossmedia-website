import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { BackLink } from "@/components/nav/BackLink";
import { Check, Clock, RefreshCcw, ShoppingCart, Sparkles, Phone } from "lucide-react";
import RequestCallModal from "@/components/RequestCallModal";

export default function PackageSelect() {
  const { slug } = useParams();
  const nav = useNavigate();
  const { user, refresh } = useAuth();
  const [service, setService] = useState(null);
  const [packages, setPackages] = useState([]);
  const [wallet, setWallet] = useState(null);
  const [confirming, setConfirming] = useState(null);
  const [busy, setBusy] = useState(false);
  const [showCall, setShowCall] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const s = await api.get(`/services/${slug}`); setService(s.data);
        const p = await api.get(`/paid-services/${slug}/packages`); setPackages(p.data);
        const w = await api.get(`/wallet`); setWallet(w.data);
      } catch (e) { toast.error("Could not load packages"); }
    })();
  }, [slug]);

  const total = useMemo(() => (wallet?.purchased_credits || 0) + (wallet?.bonus_credits || 0), [wallet]);

  const checkout = async () => {
    if (!confirming) return;
    setBusy(true);
    try {
      const { data } = await api.post("/artist/paid-services/checkout", { package_id: confirming.id });
      await refresh();
      toast.success("Payment confirmed — let's collect your brief");
      nav(`/artist/services/${slug}/order/${data.order_id}`);
    } catch (err) {
      const msg = err.response?.data?.detail || "Checkout failed";
      if (err.response?.status === 402) {
        toast.error("Not enough credits. Redirecting to Buy Credits…");
        setTimeout(() => nav("/artist/wallet?buy=1"), 1200);
      } else {
        toast.error(msg);
      }
    } finally { setBusy(false); setConfirming(null); }
  };

  if (!service) return <div className="p-8 text-slate-400">Loading…</div>;

  return (
    <div className="p-8 max-w-6xl">
      <BackLink to="/artist/services" label="More Services" />
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-2">{service.name}</h1>
      <p className="text-slate-500 mb-2">{service.one_liner}</p>
      <div className="text-xs text-slate-500 mb-6">Wallet: <strong className="text-slate-800">{total.toLocaleString()} credits</strong> ({(wallet?.purchased_credits || 0).toLocaleString()} credits + {(wallet?.bonus_credits || 0).toLocaleString()} referral credits, referral credits used first)</div>

      <div className="grid md:grid-cols-3 gap-4 mb-8">
        {packages.map(p => {
          const paused = !p.instant_checkout_enabled;
          const canAfford = total >= p.credits;
          return (
            <div key={p.id} className={`card p-6 flex flex-col relative ${p.badge ? "ring-2 ring-pink-300" : ""}`} data-testid={`pkg-${p.slug}`}>
              {p.badge && <span className="absolute -top-3 left-4 cm-gradient text-white text-[10px] font-bold uppercase tracking-widest px-3 py-1 rounded-full">{p.badge}</span>}
              <div className="font-heading font-bold text-lg text-slate-900 mb-1">{p.name}</div>
              <div className="text-3xl font-heading font-extrabold cm-gradient-text mb-4">{p.credits.toLocaleString()}<span className="text-sm text-slate-400 font-normal ml-1">credits</span></div>
              <div className="flex items-center gap-4 text-xs text-slate-500 mb-4">
                <span className="inline-flex items-center gap-1"><Clock className="w-3.5 h-3.5" /> {p.delivery_days} day{p.delivery_days > 1 ? "s" : ""}</span>
                <span className="inline-flex items-center gap-1"><RefreshCcw className="w-3.5 h-3.5" /> {p.revisions} revision{p.revisions > 1 ? "s" : ""}</span>
              </div>
              <ul className="space-y-1.5 text-sm text-slate-700 mb-5 flex-1">
                {(p.scope || []).map((s, i) => <li key={i} className="flex gap-2"><Check className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" /><span>{s}</span></li>)}
              </ul>
              {paused ? (
                <button onClick={() => setShowCall(true)} className="btn-outline w-full justify-center" data-testid={`pkg-${p.slug}-call`}><Phone className="w-4 h-4" /> Currently at capacity — Request a Call</button>
              ) : (
                <button onClick={() => setConfirming(p)} disabled={!canAfford} className={`w-full justify-center ${canAfford ? "btn-primary" : "btn-outline opacity-60 cursor-not-allowed"}`} data-testid={`pkg-${p.slug}-order`}>
                  <ShoppingCart className="w-4 h-4" /> {canAfford ? "Order with credits" : "Not enough credits"}
                </button>
              )}
              {!canAfford && !paused && (
                <Link to="/artist/wallet?buy=1" className="text-xs text-center text-pink-600 mt-2 hover:underline" data-testid={`pkg-${p.slug}-buy`}>Buy credits to unlock →</Link>
              )}
            </div>
          );
        })}
      </div>

      <div className="text-center border-t border-slate-100 pt-6">
        <p className="text-sm text-slate-500 mb-3">Need something custom — like a bigger reels package, or footage shoot?</p>
        <button onClick={() => setShowCall(true)} className="btn-outline" data-testid="pkg-request-call"><Phone className="w-4 h-4" /> Request a Call</button>
      </div>

      {confirming && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center p-4 z-50" data-testid="checkout-dialog">
          <div className="bg-white rounded-2xl p-6 max-w-sm w-full">
            <div className="cm-gradient text-white text-[10px] font-bold uppercase tracking-widest px-3 py-1 rounded-full inline-block mb-3">Confirm payment</div>
            <h3 className="text-xl font-heading font-extrabold text-slate-900 mb-2">Order {confirming.name}?</h3>
            <div className="rounded-xl bg-slate-50 p-3 text-sm space-y-1 mb-4">
              <div className="flex justify-between"><span>Credits charged</span><strong>{confirming.credits.toLocaleString()}</strong></div>
              <div className="flex justify-between"><span>Wallet after</span><strong>{(total - confirming.credits).toLocaleString()}</strong></div>
              <div className="flex justify-between text-xs text-slate-500"><span>Delivery</span><span>{confirming.delivery_days} days</span></div>
              <div className="flex justify-between text-xs text-slate-500"><span>Revisions</span><span>{confirming.revisions} included</span></div>
            </div>
            <p className="text-xs text-slate-500 mb-4">Once confirmed, we'll ask for your brief (footage, references, deadline). Delivery starts after the brief is submitted.</p>
            <div className="flex gap-2">
              <button onClick={() => setConfirming(null)} disabled={busy} className="btn-outline flex-1 justify-center" data-testid="checkout-cancel">Cancel</button>
              <button onClick={checkout} disabled={busy} className="btn-primary flex-1 justify-center" data-testid="checkout-confirm">{busy ? "Charging…" : "Pay & continue"}</button>
            </div>
          </div>
        </div>
      )}

      <RequestCallModal open={showCall} onClose={() => setShowCall(false)} slug={slug} serviceName={service?.name || slug} />
    </div>
  );
}
