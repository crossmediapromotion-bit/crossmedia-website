import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Phone, MessageCircle, Mail } from "lucide-react";
import api from "@/lib/api";

const digits = (p) => (p || "").replace(/\D/g, "");

export function CallIcons({ phone, testid = "contact" }) {
  if (!phone) return null;
  return (
    <span className="inline-flex items-center gap-1.5">
      <a href={`tel:+${digits(phone)}`} className="w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 flex items-center justify-center" title="Call" data-testid={`${testid}-call`}><Phone className="w-3.5 h-3.5" /></a>
      <a href={`https://wa.me/${digits(phone)}`} target="_blank" rel="noreferrer" className="w-8 h-8 rounded-full bg-emerald-100 hover:bg-emerald-200 text-emerald-700 flex items-center justify-center" title="WhatsApp" data-testid={`${testid}-wa`}><MessageCircle className="w-3.5 h-3.5" /></a>
    </span>
  );
}

export function PersonLink({ id, label = "Open record →", testid }) {
  if (!id) return null;
  return <Link to={`/admin/person/${id}`} onClick={e => e.stopPropagation()} className="text-xs text-pink-600 font-semibold hover:underline" data-testid={testid || `person-link-${id}`}>{label}</Link>;
}

const cache = {};
const load = (id) => (cache[id] = cache[id] || api.get(`/admin/contacts/${id}`).then(r => r.data).catch(() => null));

export function ContactLine({ userId, label = "Account" }) {
  const [c, setC] = useState(null);
  useEffect(() => { if (userId) { load(userId).then(setC); } }, [userId]);
  if (!userId || !c) return null;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600 mt-1" data-testid={`contact-${userId}`}>
      <span className="font-semibold text-slate-800">{label}: {c.name || "—"}</span>
      {c.email && <a href={`mailto:${c.email}`} className="inline-flex items-center gap-1 text-pink-600 hover:underline" data-testid={`contact-email-${userId}`}><Mail className="w-3 h-3" />{c.email}</a>}
      {c.phone && <span data-testid={`contact-phone-${userId}`}>{c.phone}</span>}
      {c.country && <span>{c.country}</span>}
      <CallIcons phone={c.phone} testid={`contact-${userId}`} />
      <Link to={`/admin/person/${userId}`} className="text-pink-600 font-semibold hover:underline" data-testid={`contact-record-${userId}`}>Full record →</Link>
    </div>
  );
}
