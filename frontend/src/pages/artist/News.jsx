import { useEffect, useState } from "react";
import { Link, useParams, useNavigate } from "react-router-dom";
import { BackLink } from "@/components/nav/BackLink";
import api from "@/lib/api";
import { toast } from "sonner";
import { Newspaper, CalendarDays, MapPin, ExternalLink, Pin, ChevronLeft, CalendarPlus, User } from "lucide-react";

export const NEWS_TYPES = {
  event: { label: "Event", cls: "bg-pink-100 text-pink-700" },
  launch: { label: "Launch", cls: "bg-violet-100 text-violet-700" },
  award: { label: "Award", cls: "bg-amber-100 text-amber-800" },
  deadline: { label: "Deadline", cls: "bg-red-100 text-red-700" },
  workshop: { label: "Workshop", cls: "bg-blue-100 text-blue-700" },
  industry_news: { label: "Industry News", cls: "bg-slate-100 text-slate-700" },
};

const fmtDate = (iso) => {
  if (!iso) return "";
  try { return new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: iso.includes("T") ? "2-digit" : undefined, minute: iso.includes("T") ? "2-digit" : undefined }); } catch { return iso; }
};

export function NewsCard({ n }) {
  const meta = NEWS_TYPES[n.type] || NEWS_TYPES.industry_news;
  return (
    <Link to={`/artist/news/${n.id}`} className="card p-4 hover:shadow-lg hover:-translate-y-1 transition block relative" data-testid={`news-card-${n.id}`}>
      {n.pinned && <span className="absolute top-3 right-3 text-[10px] font-bold cm-gradient text-white rounded-full px-2 py-0.5 flex items-center gap-1"><Pin className="w-3 h-3" /> Pinned</span>}
      {n.image_key && <img src={`/api/news-image?key=${n.image_key}`} className="w-full h-28 object-cover rounded-lg mb-3" alt="" />}
      <span className={`text-[10px] font-bold uppercase tracking-widest rounded-full px-2 py-0.5 ${meta.cls}`}>{meta.label}</span>
      <div className="font-heading font-bold text-slate-900 mt-2 leading-snug">{n.title}</div>
      <div className="text-xs text-slate-500 mt-1 line-clamp-2">{n.summary}</div>
      <div className="flex items-center justify-between mt-3 text-[11px] text-slate-400">
        <span className="flex items-center gap-1"><CalendarDays className="w-3 h-3" /> {n.is_past ? "Past" : fmtDate(n.event_date) || "—"}</span>
        <span className="flex items-center gap-1"><MapPin className="w-3 h-3" /> {n.city || "Online"}</span>
      </div>
    </Link>
  );
}

export function NewsStrip() {
  const [items, setItems] = useState([]);
  useEffect(() => { api.get("/news").then(r => setItems((r.data || []).slice(0, 3))).catch(() => {}); }, []);
  if (!items.length) return null;
  return (
    <div className="mb-6" data-testid="dashboard-news-strip">
      <div className="flex items-center gap-3 mb-3">
        <div className="w-9 h-9 rounded-full cm-gradient flex items-center justify-center"><Newspaper className="w-4 h-4 text-white" /></div>
        <div className="flex-1"><h3 className="font-heading font-bold text-lg text-slate-900">Industry Updates</h3></div>
      </div>
      <div className="grid md:grid-cols-3 gap-3">
        {items.map(n => <NewsCard key={n.id} n={n} />)}
      </div>
    </div>
  );
}

export function NewsDetail() {
  const { nid } = useParams();
  const nav = useNavigate();
  const [n, setN] = useState(null);
  useEffect(() => {
    api.get(`/news/${nid}`).then(r => setN(r.data)).catch(() => { toast.error("Not found"); nav("/artist"); });
  }, [nid]);
  if (!n) return <div className="p-8 text-sm text-slate-500">Loading…</div>;
  const meta = NEWS_TYPES[n.type] || NEWS_TYPES.industry_news;
  const ics = () => {
    api.get(`/news/${nid}/ics`, { responseType: "blob" }).then(res => {
      const a = document.createElement("a"); a.href = URL.createObjectURL(res.data); a.download = `${n.id}.ics`; a.click();
    }).catch(() => toast.error("Download failed"));
  };
  return (
    <div className="p-8 max-w-3xl">
      <BackLink to="/artist" label="Dashboard" />
      {n.image_key && <img src={`/api/news-image?key=${n.image_key}`} className="w-full h-52 object-cover rounded-2xl mb-4" alt="" />}
      <span className={`text-[10px] font-bold uppercase tracking-widest rounded-full px-2 py-0.5 ${meta.cls}`}>{meta.label}</span>
      <h1 className="text-3xl md:text-4xl font-heading font-extrabold text-slate-900 mt-2 mb-2">{n.title}</h1>
      <p className="text-slate-600 mb-4">{n.summary}</p>
      <div className="card p-5 space-y-3 mb-4" data-testid="news-detail">
        <div className="flex items-center gap-2 text-sm"><CalendarDays className="w-4 h-4 text-pink-600" /> {fmtDate(n.event_date) || "—"} {n.is_past && <span className="text-[10px] bg-slate-100 rounded-full px-2 py-0.5 text-slate-500 font-bold">Past</span>}</div>
        {n.venue && <div className="flex items-center gap-2 text-sm"><MapPin className="w-4 h-4 text-pink-600" /> {n.venue}{n.city ? `, ${n.city}` : ""} <a href={`https://www.google.com/maps/search/${encodeURIComponent((n.venue || "") + " " + (n.city || ""))}`} target="_blank" rel="noreferrer" className="text-pink-600 text-xs font-bold">Maps ↗</a></div>}
        {n.organiser && <div className="flex items-center gap-2 text-sm"><User className="w-4 h-4 text-pink-600" /> {n.organiser}</div>}
        {n.description && <p className="text-sm text-slate-600 whitespace-pre-line pt-2 border-t border-slate-100">{n.description}</p>}
        <div className="flex flex-wrap gap-2 pt-2">
          {n.external_url && <a href={n.external_url} target="_blank" rel="noreferrer" className="btn-primary text-xs" data-testid="news-visit"><ExternalLink className="w-3 h-3" /> Visit / Register</a>}
          {n.event_date && <button onClick={ics} className="btn-outline text-xs" data-testid="news-ics"><CalendarPlus className="w-3 h-3" /> Add to Calendar</button>}
        </div>
      </div>
    </div>
  );
}
