import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { MessageCircle, Phone, Search, Filter, Download, StickyNote, X, Users } from "lucide-react";
import { PhoneE164Input, PhoneDisplay, isValidE164, PHONE_ERROR } from "@/components/phone/PhoneInput";

const STATUSES = ["Partial", "New", "Contacted", "Qualified", "Proposal Sent", "Won", "Lost"];
const STATUS_CLS = {
  Partial: "bg-slate-100 text-slate-600",
  New: "bg-pink-100 text-pink-700",
  Contacted: "bg-blue-100 text-blue-700",
  Qualified: "bg-indigo-100 text-indigo-700",
  "Proposal Sent": "bg-amber-100 text-amber-700",
  Won: "bg-emerald-100 text-emerald-700",
  Lost: "bg-slate-200 text-slate-500",
};

const BUDGETS = ["Under Rs. 10,000", "Rs. 10,000–25,000", "Rs. 25,000–50,000", "Rs. 50,000–1,00,000", "Above Rs. 1,00,000", "Not decided yet"];

export default function AdminEnquiries() {
  const [items, setItems] = useState([]);
  const [counters, setCounters] = useState({});
  const [f, setF] = useState({ status: "", service: "", budget: "", entry: "", q: "" });
  const [selected, setSelected] = useState(null);
  const [showManual, setShowManual] = useState(false);
  const [manual, setManual] = useState({ name: "", phone: "", services_wanted: [], budget_range: "", message: "" });
  const [notes, setNotes] = useState("");
  const [waStats, setWaStats] = useState(null);

  const load = async () => {
    const params = new URLSearchParams();
    if (f.status) params.append("status", f.status);
    if (f.service) params.append("service", f.service);
    if (f.budget) params.append("budget", f.budget);
    if (f.entry) params.append("entry", f.entry);
    if (f.q) params.append("q", f.q);
    const [r, w] = await Promise.all([
      api.get(`/admin/enquiries?${params.toString()}`),
      api.get("/admin/whatsapp-stats").catch(() => ({ data: null })),
    ]);
    setItems(r.data.items || []);
    setCounters(r.data.counters || {});
    setWaStats(w.data);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [f.status, f.service, f.budget, f.entry]);

  const doSearch = (e) => { e?.preventDefault?.(); load(); };
  const updateStatus = async (id, status, lost_reason) => {
    try { await api.patch(`/admin/enquiries/${id}`, { status, lost_reason }); toast.success("Updated"); load(); if (selected?.id === id) { const r = await api.get(`/admin/enquiries?limit=1`); const found = r.data.items.find(x => x.id === id); setSelected(found); } }
    catch { toast.error("Failed"); }
  };
  const addNote = async () => {
    if (!notes.trim() || !selected) return;
    try { await api.patch(`/admin/enquiries/${selected.id}`, { admin_note: notes }); toast.success("Note added"); setNotes(""); load(); }
    catch { toast.error("Failed"); }
  };
  const exportCsv = () => {
    const token = localStorage.getItem("cm_token");
    fetch(`${api.defaults.baseURL}/admin/enquiries/export.csv`, { headers: { Authorization: `Bearer ${token}` } })
      .then(r => r.blob()).then(b => { const url = URL.createObjectURL(b); const a = document.createElement("a"); a.href = url; a.download = "enquiries.csv"; a.click(); });
  };
  const submitManual = async () => {
    if (!manual.name || !manual.phone) return toast.error("Name and phone required");
    if (!isValidE164(manual.phone)) return toast.error(PHONE_ERROR);
    try { await api.post("/admin/enquiries/whatsapp-log", { ...manual, entry_point: "WhatsApp Manual" }); toast.success("Logged"); setShowManual(false); setManual({ name: "", phone: "", services_wanted: [], budget_range: "", message: "" }); load(); }
    catch { toast.error("Failed"); }
  };

  const digits = (p) => (p || "").replace(/\D/g, "");

  return (
    <div className="p-6 md:p-8 max-w-7xl">
      <div className="flex items-center justify-between flex-wrap gap-3 mb-6">
        <div>
          <h1 className="text-3xl font-heading font-extrabold text-slate-900">Enquiries</h1>
          <p className="text-sm text-slate-500">Unified inbox — homepage, service pages, pricing, contact & manual WhatsApp logs.</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => setShowManual(true)} className="btn-outline" data-testid="log-wa-btn"><MessageCircle className="w-4 h-4" /> Log WhatsApp enquiry</button>
          <button onClick={exportCsv} className="btn-outline" data-testid="export-csv-btn"><Download className="w-4 h-4" /> Export CSV</button>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-6">
        <div className="card p-4" data-testid="counter-today"><div className="text-[10px] uppercase tracking-widest text-slate-500 font-bold">New leads today</div><div className="text-3xl font-heading font-extrabold cm-gradient-text">{counters.today || 0}</div></div>
        <div className="card p-4" data-testid="counter-week"><div className="text-[10px] uppercase tracking-widest text-slate-500 font-bold">This week</div><div className="text-3xl font-heading font-extrabold text-slate-900">{counters.week || 0}</div></div>
        <div className="card p-4" data-testid="counter-conv"><div className="text-[10px] uppercase tracking-widest text-slate-500 font-bold">Won → conversion</div><div className="text-3xl font-heading font-extrabold text-emerald-600">{counters.conversion_rate || 0}%</div></div>
        <div className="card p-4" data-testid="counter-wa-today"><div className="text-[10px] uppercase tracking-widest text-slate-500 font-bold">WA clicks today</div><div className="text-3xl font-heading font-extrabold text-[#25D366]">{waStats?.today || 0}</div></div>
        <div className="card p-4" data-testid="counter-wa-week"><div className="text-[10px] uppercase tracking-widest text-slate-500 font-bold">WA clicks 7d</div><div className="text-3xl font-heading font-extrabold text-slate-900">{waStats?.week || 0}</div></div>
      </div>

      <form onSubmit={doSearch} className="card p-4 mb-4 flex flex-wrap gap-2 items-end" data-testid="enq-filters">
        <div className="flex-1 min-w-[220px]">
          <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Search</div>
          <div className="relative"><Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" /><input className="input-field pl-9" placeholder="Name or phone" value={f.q} onChange={e => setF({ ...f, q: e.target.value })} data-testid="enq-search" /></div>
        </div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Status</div><select className="input-field" value={f.status} onChange={e => setF({ ...f, status: e.target.value })} data-testid="enq-filter-status"><option value="">All</option>{STATUSES.map(s => <option key={s}>{s}</option>)}</select></div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Budget</div><select className="input-field" value={f.budget} onChange={e => setF({ ...f, budget: e.target.value })} data-testid="enq-filter-budget"><option value="">All</option>{BUDGETS.map(b => <option key={b}>{b}</option>)}</select></div>
        <div><div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Entry</div><select className="input-field" value={f.entry} onChange={e => setF({ ...f, entry: e.target.value })} data-testid="enq-filter-entry"><option value="">All</option>{["Have a Song", "Need Promotion", "Sticky CTA", "Contact Page", "Calculator", "Calculator PDF", "WhatsApp Manual", "Service Page"].map(x => <option key={x}>{x}</option>)}</select></div>
        <button type="submit" className="btn-primary" data-testid="enq-search-btn">Apply</button>
      </form>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="enquiries-table">
            <thead className="bg-slate-50 text-left text-[10px] font-bold text-slate-500 uppercase tracking-wider">
              <tr><th className="p-3">Date</th><th className="p-3">Name</th><th className="p-3">Type</th><th className="p-3">Services</th><th className="p-3">Budget</th><th className="p-3">Entry</th><th className="p-3">Status</th><th className="p-3">Contact</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map(e => (
                <tr key={e.id} className="hover:bg-slate-50 cursor-pointer" onClick={() => { setSelected(e); setNotes(""); }} data-testid={`enq-row-${e.id}`}>
                  <td className="p-3 whitespace-nowrap text-xs text-slate-500">{e.created_at?.slice(0, 10)}</td>
                  <td className="p-3">
                    <div className="font-bold text-slate-900">{e.name}</div>
                    <div className="text-xs text-slate-500"><PhoneDisplay value={e.phone} link={false} /></div>
                    {e.linked_prior_id && <div className="text-[10px] font-bold text-amber-700 mt-0.5">↺ duplicate within 30d</div>}
                  </td>
                  <td className="p-3">{e.i_am_a}</td>
                  <td className="p-3 max-w-[220px]"><div className="flex flex-wrap gap-1">{(e.services_wanted || []).slice(0, 3).map(s => <span key={s} className="text-[10px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">{s}</span>)}{(e.services_wanted || []).length > 3 && <span className="text-[10px] text-slate-400">+{e.services_wanted.length - 3}</span>}</div></td>
                  <td className="p-3 whitespace-nowrap text-xs">{e.budget_range || "—"}</td>
                  <td className="p-3 whitespace-nowrap text-xs">{e.entry_point}</td>
                  <td className="p-3"><span className={`text-[10px] font-bold px-2 py-1 rounded-full ${STATUS_CLS[e.status] || "bg-slate-100"}`}>{e.status}</span></td>
                  <td className="p-3" onClick={ev => ev.stopPropagation()}>
                    <div className="flex gap-1">
                      <a href={`tel:${digits(e.phone)}`} className="w-8 h-8 rounded-full bg-slate-100 hover:bg-slate-200 flex items-center justify-center" title="Call" data-testid={`enq-call-${e.id}`}><Phone className="w-3.5 h-3.5" /></a>
                      <a href={`https://wa.me/${digits(e.phone)}`} target="_blank" rel="noreferrer" className="w-8 h-8 rounded-full bg-emerald-100 hover:bg-emerald-200 text-emerald-700 flex items-center justify-center" title="WhatsApp" data-testid={`enq-wa-${e.id}`}><MessageCircle className="w-3.5 h-3.5" /></a>
                    </div>
                  </td>
                </tr>
              ))}
              {items.length === 0 && <tr><td colSpan={8} className="p-10 text-center text-slate-400">No enquiries yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      {selected && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4 overflow-y-auto" onClick={() => setSelected(null)}>
          <div className="bg-white rounded-3xl w-full max-w-2xl p-6 my-auto" onClick={e => e.stopPropagation()} data-testid="enq-detail">
            <div className="flex items-start justify-between mb-4"><div><h3 className="text-2xl font-heading font-extrabold">{selected.name}</h3><div className="text-sm text-slate-500"><PhoneDisplay value={selected.phone} /> · {selected.i_am_a}</div></div><button onClick={() => setSelected(null)}><X className="w-5 h-5 text-slate-400" /></button></div>
            <div className="grid md:grid-cols-2 gap-3 mb-4 text-sm">
              <div><b>Services:</b> {(selected.services_wanted || []).join(", ") || "—"}</div>
              <div><b>Budget:</b> {selected.budget_range || "—"}</div>
              <div><b>Entry:</b> {selected.entry_point}</div>
              <div><b>Page:</b> <span className="text-xs">{selected.page_url || "—"}</span></div>
              <div><b>Song:</b> {selected.song_name || "—"}</div>
              <div><b>Link:</b> <a href={selected.song_link} target="_blank" rel="noreferrer" className="text-pink-600 text-xs underline">{selected.song_link || "—"}</a></div>
              <div><b>Email:</b> {selected.email || "—"}</div>
              <div><b>Stage:</b> {selected.release_stage || "—"}</div>
              <div className="md:col-span-2"><b>UTM:</b> {Object.entries(selected.utm || {}).map(([k, v]) => `${k}=${v}`).join(" · ") || "—"}</div>
              {selected.message && <div className="md:col-span-2 bg-slate-50 rounded p-2"><b>Message:</b> {selected.message}</div>}
            </div>
            <div className="mb-4">
              <div className="text-[10px] font-bold uppercase text-slate-500 mb-1">Status</div>
              <div className="flex flex-wrap gap-2">
                {STATUSES.filter(s => s !== "Partial").map(s => (
                  <button key={s} onClick={() => {
                    if (s === "Lost") { const reason = prompt("Lost reason?") || ""; updateStatus(selected.id, s, reason); }
                    else updateStatus(selected.id, s);
                  }} className={`text-xs px-3 py-1.5 rounded-full font-semibold ${selected.status === s ? "cm-gradient text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`} data-testid={`enq-status-${s.replace(/\s/g, "-")}`}>{s}</button>
                ))}
              </div>
            </div>
            <div className="mb-4">
              <div className="text-[10px] font-bold uppercase text-slate-500 mb-1">Notes</div>
              <div className="space-y-1 mb-2 max-h-32 overflow-y-auto">{(selected.notes || []).map((n, i) => <div key={i} className="text-xs bg-slate-50 rounded p-2"><b>{n.by}</b> · {n.at?.slice(0, 16).replace("T", " ")}: {n.text}</div>)}</div>
              <textarea rows={2} className="input-field" placeholder="Add a note…" value={notes} onChange={e => setNotes(e.target.value)} data-testid="enq-note-input" />
              <button onClick={addNote} className="btn-outline mt-1 text-xs" data-testid="enq-note-add"><StickyNote className="w-3 h-3" /> Add note</button>
            </div>
          </div>
        </div>
      )}

      {showManual && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" onClick={() => setShowManual(false)}>
          <div className="bg-white rounded-3xl w-full max-w-md p-6" onClick={e => e.stopPropagation()} data-testid="log-wa-modal">
            <h3 className="text-2xl font-heading font-extrabold mb-3">Log a WhatsApp enquiry</h3>
            <input className="input-field mb-2" placeholder="Name" value={manual.name} onChange={e => setManual({ ...manual, name: e.target.value })} data-testid="log-wa-name" />
            <PhoneE164Input className="mb-2" value={manual.phone} onChange={v => setManual(m => ({ ...m, phone: v }))} testid="log-wa-phone" placeholder="Phone" />
            <input className="input-field mb-2" placeholder="Budget range (optional)" value={manual.budget_range} onChange={e => setManual({ ...manual, budget_range: e.target.value })} />
            <textarea rows={3} className="input-field mb-3" placeholder="What did they ask?" value={manual.message} onChange={e => setManual({ ...manual, message: e.target.value })} />
            <button onClick={submitManual} className="btn-primary w-full" data-testid="log-wa-submit">Save enquiry</button>
          </div>
        </div>
      )}
    </div>
  );
}
