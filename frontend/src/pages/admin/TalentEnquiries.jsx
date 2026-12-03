import { useEffect, useMemo, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { PhoneDisplay } from "@/components/phone/PhoneInput";

const CATS = [
  { key: "model", label: "Models" },
  { key: "female_vocalist", label: "Female Vocalists" },
  { key: "male_vocalist", label: "Male Vocalists" },
  { key: "lyricist", label: "Lyricists" },
  { key: "music_director", label: "Music Directors" },
];
const LABEL = Object.fromEntries(CATS.map(c => [c.key, c.label]));
const STATUS = ["new", "in_progress", "connected", "closed"];

export default function AdminTalentEnquiries() {
  const [list, setList] = useState([]);
  const [catFilter, setCatFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");

  const load = async () => {
    const q = catFilter === "all" ? "" : `?category=${catFilter}`;
    const r = await api.get(`/admin/talent-enquiries${q}`);
    setList(r.data);
  };
  useEffect(() => { load(); }, [catFilter]);

  const update = async (id, patch) => {
    try { await api.put(`/admin/talent-enquiries/${id}`, patch); toast.success("Updated"); load(); }
    catch { toast.error("Failed"); }
  };

  const visible = useMemo(() => list.filter(e => statusFilter === "all" || e.status === statusFilter), [list, statusFilter]);

  return (
    <div className="p-8">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-4">Talent Enquiries ({visible.length})</h1>
      <div className="flex flex-wrap gap-2 mb-6">
        <select value={catFilter} onChange={e => setCatFilter(e.target.value)} className="input-field w-auto text-sm" data-testid="admin-enq-cat-filter">
          <option value="all">All categories</option>
          {CATS.map(c => <option key={c.key} value={c.key}>{c.label}</option>)}
        </select>
        <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)} className="input-field w-auto text-sm" data-testid="admin-enq-status-filter">
          <option value="all">All statuses</option>
          {STATUS.map(s => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
        </select>
      </div>

      <div className="space-y-3">
        {visible.map(e => (
          <div key={e.id} className="card p-5" data-testid={`admin-enq-${e.id}`}>
            <div className="flex flex-wrap justify-between items-start gap-3 mb-3">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-heading font-bold text-lg">{e.talent_name}</span>
                  <span className="text-xs px-2 py-0.5 rounded-full bg-pink-50 text-pink-700 font-semibold">{LABEL[e.category] || e.category}</span>
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  From <b>{e.artist_name}</b> · <PhoneDisplay value={e.artist_phone} /> · {e.artist_email} · {new Date(e.created_at).toLocaleString()}
                </div>
              </div>
              <select value={e.status} onChange={ev => update(e.id, { status: ev.target.value })} className="input-field w-auto text-sm" data-testid={`admin-enq-status-${e.id}`}>
                {STATUS.map(s => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
              </select>
            </div>
            <details className="text-sm">
              <summary className="cursor-pointer text-slate-500 hover:text-slate-800">Show enquiry details</summary>
              <pre className="mt-2 text-xs bg-slate-50 p-3 rounded-lg whitespace-pre-wrap font-mono">{JSON.stringify(e.details, null, 2)}</pre>
            </details>
            <textarea
              rows={2}
              placeholder="Internal notes"
              defaultValue={e.admin_notes || ""}
              onBlur={ev => ev.target.value !== (e.admin_notes || "") && update(e.id, { admin_notes: ev.target.value })}
              className="input-field text-xs mt-2"
              data-testid={`admin-enq-notes-${e.id}`}
            />
          </div>
        ))}
        {visible.length === 0 && <div className="card p-10 text-center text-slate-400">No enquiries yet</div>}
      </div>
    </div>
  );
}
