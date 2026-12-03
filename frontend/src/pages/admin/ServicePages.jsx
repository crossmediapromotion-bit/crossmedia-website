import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Save, ChevronDown, ChevronUp, GripVertical } from "lucide-react";

const FIELDS = ["one_liner", "hero_note", "what_this_is", "who_this_is_for", "good_to_know", "category", "price_label"];

function OrderPanel({ pages, groups, onSaved }) {
  const [tree, setTree] = useState([]);
  const [drag, setDrag] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!pages.length) return;
    const byCat = pages.reduce((a, p) => { (a[p.category || "Other"] = a[p.category || "Other"] || []).push(p); return a; }, {});
    for (const cards of Object.values(byCat)) cards.sort((a, b) => (a.order || 100) - (b.order || 100) || (a.name || "").localeCompare(b.name || ""));
    const known = groups.filter(g => byCat[g]);
    const extra = Object.keys(byCat).filter(c => !groups.includes(c)).sort();
    setTree([...known, ...extra].map(name => ({ name, cards: byCat[name] })));
  }, [pages, groups]);

  const move = (arr, from, to) => { const c = [...arr]; const [x] = c.splice(from, 1); c.splice(to, 0, x); return c; };
  const isFree = (g) => g.name === "Free with Every Account";

  const dropGroup = (gi) => {
    if (!drag || drag.type !== "group" || drag.gi === gi) return;
    if (isFree(tree[drag.gi]) || isFree(tree[gi])) return;
    setTree(move(tree, drag.gi, gi));
  };
  const dropCard = (gi, ci) => {
    if (!drag || drag.type !== "card" || drag.gi !== gi || drag.ci === ci) return;
    const t = tree.map(g => ({ ...g, cards: [...g.cards] }));
    t[gi].cards = move(t[gi].cards, drag.ci, ci);
    setTree(t);
  };

  const save = async () => {
    setBusy(true);
    try {
      await api.put("/admin/service-groups", { groups: tree.map(g => g.name) });
      const calls = [];
      tree.forEach((g, gi) => g.cards.forEach((c, ci) => calls.push(api.put(`/admin/service-pages/${c.slug}`, { order: (gi + 1) * 100 + ci }))));
      await Promise.all(calls);
      toast.success("Order saved");
      onSaved();
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
    finally { setBusy(false); }
  };

  return (
    <div className="card p-5 mb-6" data-testid="order-panel">
      <div className="flex items-center justify-between flex-wrap gap-2 mb-1">
        <div className="font-heading font-bold text-slate-900">Group & card order</div>
        <button onClick={save} disabled={busy} className="btn-primary text-xs" data-testid="order-save"><Save className="w-3 h-3" /> {busy ? "Saving…" : "Save order"}</button>
      </div>
      <div className="text-xs text-slate-500 mb-3">Drag groups and cards to reorder the Our Services page (public site + artist dashboard). The free group always stays first; drag cards only within their own group.</div>
      <div className="space-y-2">
        {tree.map((g, gi) => (
          <div key={g.name}
            draggable={!isFree(g)}
            onDragStart={e => { setDrag({ type: "group", gi }); e.dataTransfer.effectAllowed = "move"; }}
            onDragOver={e => e.preventDefault()}
            onDrop={() => dropGroup(gi)}
            className={`rounded-xl border border-slate-200 ${drag?.type === "group" && drag.gi === gi ? "opacity-50" : ""}`}
            data-testid={`order-group-${gi}`}>
            <div className="flex items-center gap-2 px-3 py-2 bg-slate-50 rounded-t-xl">
              <GripVertical className={`w-4 h-4 ${isFree(g) ? "text-slate-200" : "text-slate-400 cursor-grab"}`} />
              <span className="text-xs font-bold uppercase tracking-widest text-slate-600">{g.name}</span>
              {isFree(g) && <span className="text-[10px] text-slate-400">(always shown first)</span>}
            </div>
            <div className="p-2 space-y-1">
              {g.cards.map((c, ci) => (
                <div key={c.slug}
                  draggable
                  onDragStart={e => { e.stopPropagation(); setDrag({ type: "card", gi, ci }); }}
                  onDragOver={e => e.preventDefault()}
                  onDrop={e => { e.stopPropagation(); dropCard(gi, ci); }}
                  className={`flex items-center gap-2 px-2 py-1.5 rounded-lg bg-white border border-slate-100 text-sm cursor-grab ${drag?.type === "card" && drag.gi === gi && drag.ci === ci ? "opacity-50" : ""}`}
                  data-testid={`order-card-${c.slug}`}>
                  <GripVertical className="w-3.5 h-3.5 text-slate-300" />
                  <span className="text-slate-700">{c.name}</span>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function AdminServicePages() {
  const [pages, setPages] = useState([]);
  const [groups, setGroups] = useState([]);
  const [expanded, setExpanded] = useState(null);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState({});

  const load = () => {
    api.get("/admin/service-pages").then(r => setPages(r.data));
    api.get("/service-groups").then(r => setGroups(r.data.groups || [])).catch(() => {});
  };
  useEffect(() => { load(); }, []);

  const setLocal = (slug, patch) => setEditing(prev => ({ ...prev, [slug]: { ...(prev[slug] || {}), ...patch } }));

  const save = async (slug) => {
    const patch = editing[slug];
    if (!patch) return;
    setBusy(true);
    try {
      // parse JSON fields
      const clean = { ...patch };
      for (const k of ["how_it_works", "what_you_get", "faq", "cta"]) {
        if (typeof clean[k] === "string") clean[k] = JSON.parse(clean[k]);
      }
      await api.put(`/admin/service-pages/${slug}`, clean);
      toast.success("Saved");
      setEditing(prev => { const c = { ...prev }; delete c[slug]; return c; });
      load();
    } catch (e) { toast.error(e.response?.data?.detail || (e.message || "Save failed")); }
    finally { setBusy(false); }
  };

  const getVal = (p, k) => {
    const edit = editing[p.slug];
    if (edit && k in edit) return edit[k];
    if (["how_it_works", "what_you_get", "faq", "cta"].includes(k)) return JSON.stringify(p[k] || (k === "cta" ? {} : []), null, 2);
    return p[k] || "";
  };

  const getCtaMode = (p) => editing[p.slug]?.cta_mode ?? p.cta_mode ?? (p.is_free ? "learn_more" : "request_call");
  const getCtaTarget = (p) => (p.slug in editing && "cta_target" in editing[p.slug]) ? editing[p.slug].cta_target : (p.cta_target || "");
  const getCtaLabel = (p) => (p.slug in editing && "cta_label" in editing[p.slug]) ? editing[p.slug].cta_label : (p.cta_label || "");

  return (
    <div className="p-6 md:p-8 max-w-5xl">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-1">Service Pages</h1>
      <p className="text-sm text-slate-500 mb-6">Edit every service detail page — copy, steps, benefits, FAQ and the CTA — no code change needed.</p>

      <OrderPanel pages={pages} groups={groups} onSaved={load} />

      <div className="space-y-3">
        {pages.map(p => {
          const open = expanded === p.slug;
          return (
            <div key={p.slug} className="card p-0 overflow-hidden" data-testid={`svcpage-${p.slug}`}>
              <button onClick={() => setExpanded(open ? null : p.slug)} className="w-full text-left p-4 flex items-center justify-between hover:bg-slate-50">
                <div>
                  <div className="font-heading font-bold text-slate-900">{p.name}</div>
                  <div className="text-xs text-slate-500">/{p.slug} · {p.is_free ? "FREE" : (p.price_label || "Paid")} · {p.category} · {({learn_more: "Learn More page", request_call: "Request a Call", direct_link: "Direct link"})[getCtaMode(p)] || getCtaMode(p)}</div>
                </div>
                {open ? <ChevronUp className="w-4 h-4 text-slate-400" /> : <ChevronDown className="w-4 h-4 text-slate-400" />}
              </button>
              {open && (
                <div className="p-4 border-t border-slate-100 space-y-3">
                  <div>
                    <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Card button (CTA mode)</div>
                    <div className="flex gap-2 flex-wrap">
                      {[["learn_more", "Learn More → detail page"], ["request_call", "Request a Call"], ["direct_link", "Direct link"]].map(([v, l]) => (
                        <button key={v} onClick={() => setLocal(p.slug, { cta_mode: v })} className={`text-xs px-3 py-1.5 rounded-full font-semibold ${getCtaMode(p) === v ? "cm-gradient text-white" : "bg-slate-100 text-slate-600"}`} data-testid={`sp-${p.slug}-cta-${v}`}>{l}</button>
                      ))}
                    </div>
                    <div className="text-[11px] text-slate-400 mt-1">"Learn More" opens this detail page. "Request a Call" opens the enquiry modal with the service name. "Direct link" navigates the visitor to a chosen page (logged-out visitors are sent to login/signup first).</div>
                    {getCtaMode(p) === "direct_link" && (
                      <div className="mt-3 space-y-2">
                        <div>
                          <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Target path (e.g. /artist/influencers)</div>
                          <input className="input-field text-sm" value={getCtaTarget(p)} onChange={e => setLocal(p.slug, { cta_target: e.target.value })} placeholder="/artist/influencers" data-testid={`sp-${p.slug}-cta-target`} />
                        </div>
                        <div>
                          <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">Button label</div>
                          <input className="input-field text-sm" value={getCtaLabel(p)} onChange={e => setLocal(p.slug, { cta_label: e.target.value })} placeholder="Browse Creators" data-testid={`sp-${p.slug}-cta-label`} />
                        </div>
                      </div>
                    )}
                  </div>
                  {FIELDS.map(k => (
                    <div key={k}>
                      <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">{k.replace(/_/g, " ")}</div>
                      {["what_this_is", "who_this_is_for", "good_to_know"].includes(k)
                        ? <textarea rows={2} className="input-field" value={getVal(p, k)} onChange={e => setLocal(p.slug, { [k]: e.target.value })} data-testid={`sp-${p.slug}-${k}`} />
                        : <input className="input-field" value={getVal(p, k)} onChange={e => setLocal(p.slug, { [k]: e.target.value })} data-testid={`sp-${p.slug}-${k}`} />}
                    </div>
                  ))}
                  {["how_it_works", "what_you_get", "faq", "cta"].map(k => (
                    <div key={k}>
                      <div className="text-[10px] font-bold text-slate-500 uppercase mb-1">{k.replace(/_/g, " ")} (JSON)</div>
                      <textarea rows={6} className="input-field font-mono text-xs" value={getVal(p, k)} onChange={e => setLocal(p.slug, { [k]: e.target.value })} data-testid={`sp-${p.slug}-${k}`} />
                    </div>
                  ))}
                  <button onClick={() => save(p.slug)} disabled={busy || !editing[p.slug]} className="btn-primary disabled:opacity-40" data-testid={`sp-${p.slug}-save`}><Save className="w-4 h-4" /> Save changes</button>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
