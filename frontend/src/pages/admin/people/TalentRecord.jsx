import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { BackLink } from "@/components/nav/BackLink";
import { Section, KV, MessageBar, SimpleList, fmtD } from "./RecordParts";

export function TalentRecord() {
  const { id } = useParams();
  const [d, setD] = useState(null);
  useEffect(() => { api.get(`/admin/people/talent/${id}`).then(r => setD(r.data)).catch(e => toast.error(formatErr(e.response?.data?.detail))); }, [id]);
  if (!d) return <div className="p-8 text-slate-400">Loading…</div>;
  const t = d.talent;
  return (
    <div className="p-4 md:p-8 space-y-4 max-w-5xl" data-testid="talent-record">
      <BackLink to="/admin/talent" label="Talent" />
      <div className="card p-5 flex gap-4 items-center">
        {t.photo_url ? <img src={t.photo_url} alt="" className="w-16 h-16 rounded-full object-cover" /> : <div className="w-16 h-16 rounded-full bg-slate-200" />}
        <div className="flex-1"><h1 className="text-2xl font-heading font-extrabold" data-testid="talent-name">{t.name}</h1><div className="text-xs text-slate-500">{t.category} · {t.status} · {t.available ? "available" : "not available"}</div>
          <div className="mt-2"><MessageBar phone={t.phone || t.whatsapp} email={t.admin_email} /></div></div>
        <Link to="/admin/talent" className="text-xs font-bold text-pink-600" data-testid="talent-edit">Edit in Talent list →</Link>
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Section title="Talent profile" testid="talent-profile">
          <KV k="Roles / services" v={(t.services || []).join?.(", ") || t.services} /><KV k="Genres" v={(t.genres || []).join?.(", ")} /><KV k="Languages" v={(t.languages || []).join?.(", ")} />
          <KV k="City" v={t.city} /><KV k="Instagram" v={t.instagram} /><KV k="Bio" v={t.bio} />{t.user_id && <KV k="Account" v={<Link className="text-pink-600" to={`/admin/person/${t.user_id}`}>Open account →</Link>} />}
        </Section>
        <Section title="Review status" testid="talent-review"><SimpleList rows={d.listings} empty="No self-submitted listing." cols={[["Status", x => x.status], ["Submitted", x => fmtD(x.created_at)], ["Reason", x => x.decline_reason || ""], ["", () => <Link className="text-pink-600" to="/admin/talent?tab=profiles">Review queue</Link>]]} /></Section>
        <Section title="Enquiries" testid="talent-enquiries"><SimpleList rows={d.enquiries} empty="No enquiries." cols={[["From", x => x.name || x.artist_name], ["Status", x => x.status], ["Date", x => fmtD(x.created_at)]]} /></Section>
      </div>
    </div>
  );
}

export function Resolve() {
  const { id } = useParams();
  const nav = useNavigate();
  const [err, setErr] = useState("");
  useEffect(() => { api.get(`/admin/people/resolve/${id}`).then(r => nav(r.data.path, { replace: true })).catch(e => setErr(formatErr(e.response?.data?.detail))); }, [id, nav]);
  return <div className="p-8 text-slate-500" data-testid="resolve-person">{err || "Opening record…"}</div>;
}
