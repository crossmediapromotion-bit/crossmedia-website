import { useEffect, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import api from "@/lib/api";
import { toast } from "sonner";
import { CheckCircle2, Send } from "lucide-react";
import { BackLink } from "@/components/nav/BackLink";
import { LeaveGuard, allowLeave } from "@/components/nav/LeaveGuard";

export default function OrderBrief() {
  const { slug, orderId } = useParams();
  const nav = useNavigate();
  const [order, setOrder] = useState(null);
  const [f, setF] = useState({ footage_urls: "", reference_urls: "", references_text: "", deadline: "", notes: "" });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get(`/artist/paid-services/orders/${orderId}`);
        setOrder(data);
      } catch { toast.error("Order not found"); nav(`/artist/services/${slug}/packages`); }
    })();
  }, [orderId, slug, nav]);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const payload = {
        footage_urls: f.footage_urls.split("\n").map(s => s.trim()).filter(Boolean),
        reference_urls: f.reference_urls.split("\n").map(s => s.trim()).filter(Boolean),
        references_text: f.references_text.trim() || null,
        deadline: f.deadline || null,
        notes: f.notes.trim() || null,
      };
      await api.post(`/artist/paid-services/orders/${orderId}/brief`, payload);
      toast.success("Brief submitted — our team is on it");
      allowLeave();
      nav("/artist/campaigns");
    } catch (err) {
      toast.error(err.response?.data?.detail || "Could not submit brief");
    } finally { setBusy(false); }
  };

  if (!order) return <div className="p-8 text-slate-400">Loading…</div>;

  const paid = order.status !== "paid_pending_brief";
  const dirty = !paid && Object.values(f).some(Boolean);

  return (
    <div className="p-8 max-w-3xl">
      <LeaveGuard when={dirty} />
      <BackLink to="/artist/services" label="More Services" />
      <div className="card p-4 mb-6 flex items-center gap-3 bg-emerald-50 border-emerald-200">
        <CheckCircle2 className="w-6 h-6 text-emerald-600" />
        <div>
          <div className="font-heading font-bold text-emerald-900">Payment confirmed</div>
          <div className="text-xs text-emerald-800">{order.credits_charged.toLocaleString()} credits charged · Order #{orderId.slice(0, 8).toUpperCase()}</div>
        </div>
      </div>

      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-2">Tell us about your project</h1>
      <p className="text-slate-500 mb-6">We'll start work as soon as this brief is in.</p>

      {paid ? (
        <div className="card p-6 text-center">
          <div className="font-heading font-bold text-slate-900 mb-2">Brief already submitted</div>
          <p className="text-sm text-slate-500 mb-4">Track this order under <Link to="/artist/campaigns" className="text-pink-600 font-semibold">My Campaigns</Link>.</p>
        </div>
      ) : (
        <form onSubmit={submit} className="card p-6 space-y-4" data-testid="brief-form">
          <div>
            <div className="text-sm font-bold text-slate-800 mb-1">Footage / raw file links</div>
            <div className="text-xs text-slate-500 mb-1">One link per line (Google Drive, WeTransfer, Dropbox)</div>
            <textarea rows={3} className="input-field" value={f.footage_urls} onChange={e => setF({ ...f, footage_urls: e.target.value })} placeholder="https://drive.google.com/..." data-testid="brief-footage" />
          </div>
          <div>
            <div className="text-sm font-bold text-slate-800 mb-1">Reference links</div>
            <div className="text-xs text-slate-500 mb-1">Links to reels/videos/artwork you like — one per line</div>
            <textarea rows={2} className="input-field" value={f.reference_urls} onChange={e => setF({ ...f, reference_urls: e.target.value })} placeholder="https://instagram.com/reel/..." data-testid="brief-references" />
          </div>
          <div>
            <div className="text-sm font-bold text-slate-800 mb-1">Style / mood notes</div>
            <textarea rows={3} className="input-field" value={f.references_text} onChange={e => setF({ ...f, references_text: e.target.value })} placeholder="Punchy, quick cuts, warm colour grade…" data-testid="brief-mood" />
          </div>
          <div>
            <div className="text-sm font-bold text-slate-800 mb-1">Deadline (optional)</div>
            <input type="date" className="input-field" value={f.deadline} onChange={e => setF({ ...f, deadline: e.target.value })} data-testid="brief-deadline" />
          </div>
          <div>
            <div className="text-sm font-bold text-slate-800 mb-1">Anything else</div>
            <textarea rows={2} className="input-field" value={f.notes} onChange={e => setF({ ...f, notes: e.target.value })} data-testid="brief-notes" />
          </div>
          <button disabled={busy} className="btn-primary w-full justify-center" data-testid="brief-submit"><Send className="w-4 h-4" /> {busy ? "Submitting…" : "Submit brief and start delivery"}</button>
        </form>
      )}
    </div>
  );
}
