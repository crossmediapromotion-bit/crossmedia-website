import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Sparkles, Pencil, Eye } from "lucide-react";
import api from "@/lib/api";
import { TalentListingForm, ROLE_LABELS } from "@/components/talent/TalentListingForm";

function ContactRequests({ reqs, onAct }) {
  const pending = reqs.filter(r => r.status === "pending");
  if (!pending.length) return null;
  return (
    <div className="rounded-xl p-4 mt-4 border border-amber-200 bg-amber-50" data-testid="contact-requests-panel">
      <div className="text-xs font-bold text-amber-800 uppercase tracking-widest mb-2">Contact sharing requests</div>
      {pending.map(r => (
        <div key={r.id} className="flex items-center justify-between gap-3 py-2 flex-wrap" data-testid={`contact-req-${r.id}`}>
          <div className="text-sm text-slate-700"><b>{r.artist_name}</b> wants your phone & email for their enquiry.</div>
          <div className="flex gap-2">
            <button onClick={() => onAct(r.id, "approve")} className="btn-primary text-xs" data-testid={`contact-req-approve-${r.id}`}>Approve</button>
            <button onClick={() => onAct(r.id, "decline")} className="btn-outline text-xs" data-testid={`contact-req-decline-${r.id}`}>Decline</button>
          </div>
        </div>
      ))}
    </div>
  );
}

function Preview({ f }) {
  return (
    <div className="rounded-xl bg-white border border-slate-200 p-4 mt-4 max-w-md" data-testid="tl-preview">
      <div className="text-xs font-bold uppercase tracking-widest text-slate-400 mb-2">How other artists see you</div>
      <div className="font-heading font-bold text-lg text-slate-900">{f.display_name}</div>
      <div className="text-sm text-pink-700 font-semibold">{f.roles.map(r => ROLE_LABELS[r] || r).join(" · ")}</div>
      <div className="text-sm text-slate-500">{[f.city, f.languages.join(", ")].filter(Boolean).join(" · ")}</div>
      {f.about && <p className="text-sm text-slate-700 mt-2">{f.about}</p>}
    </div>
  );
}

// "This is about you" block at the top of Find Talent: create, edit and track your own Talent Directory profile.
export function MyTalentBlock() {
  const [v, setV] = useState(null);
  const [reqs, setReqs] = useState([]);
  const [mode, setMode] = useState(window.location.hash === "#my-profile" ? "edit" : null);
  const load = () => {
    api.get("/artist/my-talent-listing").then(r => setV(r.data)).catch(() => {});
    api.get("/artist/talent-contact-requests").then(r => setReqs(r.data)).catch(() => {});
  };
  useEffect(() => { load(); }, []);
  useEffect(() => { if (v && window.location.hash === "#my-profile") document.getElementById("my-profile")?.scrollIntoView({ behavior: "smooth" }); }, [v]);
  if (!v) return null;
  const act = async (id, action) => {
    try { await api.post(`/artist/talent-contact-requests/${id}/${action}`); toast.success(action === "approve" ? "Contact shared" : "Declined — team will make the introduction"); load(); }
    catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
  };
  const remove = async () => {
    if (!window.confirm("Remove your listing from Find Talent?")) return;
    try { await api.post("/artist/my-talent-listing/remove"); toast.success("Listing removed"); load(); } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
  };
  const live = v.status === "live" || (v.is_live && v.status !== "not_listed");
  const s = v.status === "not_listed" ? "not_listed" : v.status === "live" ? "live" : v.status;
  const roles = v.form.roles.map(r => ROLE_LABELS[r] || r).join(" · ");
  const head = {
    not_listed: ["Get listed in the Talent Directory", "Singer, lyricist or music director? Other artists can find you for duets, features and songwriting — free."],
    under_review: ["Your talent profile is with our team", v.is_live ? "We review profiles within 2 working days. Your current listing stays visible until we approve the changes." : "We review profiles within 2 working days."],
    live: [`You are listed as: ${roles}`, "Any change you make goes back to our team before it is public."],
    needs_changes: ["Our team asked for changes", v.decline_reason || "Edit your profile and send it again."],
  }[s];
  return (
    <div id="my-profile" className="rounded-2xl border-2 border-pink-200 bg-gradient-to-r from-pink-50 via-white to-orange-50 p-5 mb-8" data-testid="my-talent-block" data-state={s}>
      <div className="flex items-start gap-3 flex-wrap">
        <div className="w-10 h-10 rounded-full cm-gradient flex items-center justify-center shrink-0"><Sparkles className="w-5 h-5 text-white" /></div>
        <div className="flex-1 min-w-[240px]">
          <div className="font-heading font-bold text-lg text-slate-900" data-testid="my-talent-title">{head[0]}</div>
          <div className="text-sm text-slate-600 mt-0.5" data-testid="my-talent-sub">{head[1]}</div>
          {live && v.status === "under_review" && roles && <div className="text-sm text-slate-700 mt-1">Currently listed as: <b>{roles}</b></div>}
        </div>
        <div className="flex gap-2 flex-wrap">
          <button onClick={() => setMode(mode === "edit" ? null : "edit")} className="btn-primary text-xs" data-testid="my-talent-edit">
            <Pencil className="w-3 h-3" /> {s === "not_listed" ? "Create my profile" : "Edit my profile"}</button>
          {s === "live" && <button onClick={() => setMode(mode === "preview" ? null : "preview")} className="btn-outline text-xs" data-testid="my-talent-preview"><Eye className="w-3 h-3" /> View how others see me</button>}
        </div>
      </div>
      {mode === "preview" && <Preview f={v.form} />}
      {mode === "edit" && <div className="mt-4"><TalentListingForm key={JSON.stringify(v)} view={v} onSaved={() => { load(); setMode(null); }} />
        {v.is_live && <button onClick={remove} className="mt-3 text-sm font-semibold text-rose-600 hover:underline" data-testid="tl-remove">Remove my listing</button>}</div>}
      <ContactRequests reqs={reqs} onAct={act} />
    </div>
  );
}
