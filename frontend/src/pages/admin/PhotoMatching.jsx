import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Upload, ArrowRight, Loader2 } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { CreatorAvatar, ownPhotoUrl } from "@/components/creator/CreatorAvatar";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";

const own = (u) => typeof u === "string" && u.startsWith("/api/files/");
const handleOf = (c) => (c?.handle || c?.username || "").replace(/^@+/, "");

function CreatorPicker({ creators, onPick, testid }) {
  const [q, setQ] = useState("");
  const hits = useMemo(() => {
    const s = q.trim().toLowerCase();
    return s ? creators.filter(c => `${c.name} ${handleOf(c)}`.toLowerCase().includes(s)).slice(0, 8) : [];
  }, [q, creators]);
  return (
    <div className="relative w-56">
      <input className="input-field text-sm !py-1.5" placeholder="Search creator…" value={q} onChange={e => setQ(e.target.value)} data-testid={testid} />
      {hits.length > 0 && (
        <div className="absolute z-20 mt-1 w-full bg-white border border-[#EDEDF0] rounded-xl shadow-lg max-h-64 overflow-y-auto">
          {hits.map(c => (
            <button key={c.id} type="button" onClick={() => { onPick(c); setQ(""); }} className="w-full flex items-center gap-2 px-3 py-2 text-left hover:bg-pink-50" data-testid={`${testid}-opt-${c.id}`}>
              <CreatorAvatar name={c.name} src={c.photo_url || c.profile_image} size={24} />
              <span className="text-sm truncate">{c.name} <span className="text-slate-400">@{handleOf(c)}</span></span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function MatchRow({ it, creator, creators, onConfirm, onSkip, onChange, pickOnly }) {
  const [replace, setReplace] = useState(false);
  useEffect(() => { setReplace(false); }, [creator?.id]);
  const has = creator && own(creator.photo_url || creator.profile_image);
  const blocked = !creator || (has && !replace);
  return (
    <div className="grid grid-cols-1 md:grid-cols-[auto_auto_1fr_auto] gap-4 items-center px-4 py-3 border-t border-[#EDEDF0]" data-testid={`match-row-${it.id}`}>
      <div className="flex items-center gap-3">
        <img src={ownPhotoUrl(it.url)} alt="" className="w-16 h-16 rounded-xl object-cover" />
        <div className="text-xs text-slate-500 max-w-[160px] break-all" data-testid={`match-file-${it.id}`}>{it.file}</div>
      </div>
      <ArrowRight className="hidden md:block w-4 h-4 text-slate-300" />
      <div className="min-w-0">
        {creator ? (
          <div className="flex items-center gap-3">
            <CreatorAvatar name={creator.name} src={creator.photo_url || creator.profile_image} size={40} />
            <div className="min-w-0"><div className="font-semibold text-slate-900 truncate" data-testid={`match-creator-${it.id}`}>{creator.name}</div><div className="text-xs text-slate-500">@{handleOf(creator)}</div></div>
          </div>
        ) : <div className="text-sm text-slate-400">No creator chosen</div>}
        {has && (
          <div className="mt-2 text-xs text-amber-700 flex items-center gap-2" data-testid={`match-replace-${it.id}`}>Already has a photo — replace?
            {[false, true].map(v => <button key={String(v)} type="button" onClick={() => setReplace(v)} className={`px-2 py-0.5 rounded-full border ${replace === v ? "bg-slate-900 text-white border-slate-900" : "border-[#EDEDF0]"}`} data-testid={`match-replace-${v ? "yes" : "no"}-${it.id}`}>{v ? "Yes" : "No"}</button>)}
          </div>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2 justify-end">
        <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400" data-testid={`match-status-${it.id}`}>Unconfirmed</span>
        <CreatorPicker creators={creators} onPick={c => onChange(it.id, c)} testid={`match-change-${it.id}`} />
        <button type="button" disabled={blocked} onClick={() => onConfirm(it, creator, replace)} className="btn-primary text-sm disabled:opacity-40" data-testid={`match-confirm-${it.id}`}>{pickOnly ? "Use this one" : "Confirm"}</button>
        <button type="button" onClick={() => onSkip(it)} className="btn-outline text-sm" data-testid={`match-skip-${it.id}`}>Skip</button>
      </div>
    </div>
  );
}

function Section({ title, hint, testid, children }) {
  return (
    <div className="mt-8" data-testid={testid}>
      <h2 className="font-heading font-extrabold text-lg text-slate-900">{title}</h2>
      {hint && <p className="text-sm text-slate-500 mb-2">{hint}</p>}
      <div className="rounded-2xl border border-[#EDEDF0] bg-white overflow-visible">{children}</div>
    </div>
  );
}

export default function PhotoMatching() {
  const [b, setB] = useState(null);
  const [creators, setCreators] = useState([]);
  const [over, setOver] = useState({});
  const [progress, setProgress] = useState(null);
  const [seenEnd, setSeenEnd] = useState(false);
  const [ask, setAsk] = useState(false);
  const endRef = useRef(null);
  const input = useRef(null);

  const loadCreators = () => api.get("/admin/influencers").then(r => setCreators(r.data));
  useEffect(() => { api.get("/admin/photo-batch").then(r => setB(r.data)); loadCreators(); }, []);
  const cmap = useMemo(() => Object.fromEntries(creators.map(c => [c.id, c])), [creators]);
  const creatorFor = (it) => over[it.id] || (it.creator ? cmap[it.creator.id] || it.creator : null);

  const pending = (b?.items || []).filter(i => i.status === "pending");
  const review = pending.filter(i => i.creator && !i.duplicate);
  const dups = pending.filter(i => i.duplicate);
  const unmatched = pending.filter(i => !i.creator);
  const eligible = review.filter(i => !over[i.id] && !own(cmap[i.creator.id]?.photo_url || cmap[i.creator.id]?.profile_image));

  useEffect(() => {
    setSeenEnd(false);
    if (!endRef.current) return undefined;
    const ob = new IntersectionObserver(([e]) => { if (e.isIntersecting) setSeenEnd(true); });
    ob.observe(endRef.current);
    return () => ob.disconnect();
  }, [b?.id, review.length]);

  const upload = async (files) => {
    const list = [...(files || [])].filter(f => /\.(jpe?g|png|webp|heic|heif)$/i.test(f.name));
    if (!list.length) return toast.error("No JPG, PNG, HEIC or WEBP photos found");
    const { data } = await api.post("/admin/photo-batch");
    let failed = 0;
    for (let k = 0; k < list.length; k++) {
      setProgress({ done: k, total: list.length });
      const fd = new FormData(); fd.append("file", list[k]);
      try { await api.post(`/admin/photo-batch/${data.id}/files`, fd); } catch { failed += 1; }
    }
    setProgress(null); setOver({});
    if (failed) toast.error(`${failed} file(s) could not be read (wrong type or over 5 MB)`);
    setB((await api.get(`/admin/photo-batch/${data.id}`)).data);
  };
  const confirm = async (it, c, replace) => {
    try { setB((await api.post(`/admin/photo-batch/${b.id}/items/${it.id}/confirm`, { influencer_id: c.id, replace })).data); toast.success(`Photo saved for ${c.name}`); loadCreators(); }
    catch (e) { toast.error(formatErr(e.response?.data?.detail)); }
  };
  const skip = async (it) => setB((await api.post(`/admin/photo-batch/${b.id}/items/${it.id}/skip`)).data);
  const confirmAll = async () => {
    const { data } = await api.post(`/admin/photo-batch/${b.id}/confirm-all`, { item_ids: eligible.map(i => i.id) });
    setB(data); setAsk(false); toast.success(`${data.applied_now} photos saved`); loadCreators();
  };
  const change = (id, c) => setOver(o => ({ ...o, [id]: c }));
  const rowProps = { creators, onConfirm: confirm, onSkip: skip, onChange: change };
  const byCreator = dups.reduce((m, i) => ({ ...m, [i.creator.id]: [...(m[i.creator.id] || []), i] }), {});

  return (
    <div className="p-6 md:p-8 max-w-6xl" data-testid="photo-matching-page">
      <Link to="/admin/influencers" className="text-sm text-pink-600">← Creators</Link>
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mt-2">Match photos to creators</h1>
      <p className="text-sm text-slate-500 mt-1 max-w-2xl">Upload a folder of photos. Filenames only suggest a creator — nothing is saved to any creator until you press Confirm on that row. Upload only photos we have the right to use.</p>
      <div className="flex flex-wrap items-center gap-3 mt-5">
        <button type="button" disabled={!!progress} onClick={() => input.current?.click()} className="btn-primary" data-testid="photo-batch-upload-btn"><Upload className="w-4 h-4" />Upload folder</button>
        <input ref={input} type="file" multiple webkitdirectory="" directory="" className="hidden" onChange={e => { upload(e.target.files); e.target.value = ""; }} data-testid="photo-batch-folder-input" />
        <label className="text-sm text-pink-600 cursor-pointer">or pick files<input type="file" multiple accept=".jpg,.jpeg,.png,.webp,.heic,.heif" className="hidden" onChange={e => { upload(e.target.files); e.target.value = ""; }} data-testid="photo-batch-files-input" /></label>
        {progress && <span className="text-sm text-slate-500 flex items-center gap-2"><Loader2 className="w-4 h-4 animate-spin" />Uploading {progress.done + 1} of {progress.total}</span>}
      </div>
      {b && (
        <>
          <div className="mt-6 text-sm text-slate-700" data-testid="photo-batch-summary">
            <b>{b.summary.applied}</b> applied · <b>{b.summary.skipped}</b> skipped · <b>{b.summary.unmatched}</b> unmatched{b.summary.pending > 0 ? ` · ${b.summary.pending} still to decide` : ""}
          </div>
          <Section title={`Suggested matches (${review.length})`} hint="Check each face against the creator. Every row starts unconfirmed." testid="section-review">
            {review.length === 0 && <div className="p-5 text-sm text-slate-400">Nothing waiting here.</div>}
            {review.map(it => <MatchRow key={it.id} it={it} creator={creatorFor(it)} {...rowProps} />)}
            <div ref={endRef} className="h-px" />
          </Section>
          {review.length > 0 && (
            <div className="flex items-center gap-3 mt-3">
              <button type="button" disabled={!seenEnd || !eligible.length} onClick={() => setAsk(true)} className="btn-outline disabled:opacity-40" data-testid="photo-batch-confirm-all">Confirm All</button>
              <span className="text-xs text-slate-500">{seenEnd ? `Applies the ${eligible.length} suggested rows you haven't changed. Creators who already have a photo are left as they are.` : "Scroll through the whole list first."}</span>
            </div>
          )}
          {Object.keys(byCreator).length > 0 && (
            <Section title="Creators with more than one photo" hint="Pick the one to use; the others stay unconfirmed until you skip or reassign them." testid="section-duplicates">
              {Object.values(byCreator).flat().map(it => <MatchRow key={it.id} it={it} creator={creatorFor(it)} pickOnly {...rowProps} />)}
            </Section>
          )}
          {unmatched.length > 0 && (
            <Section title={`Photos that matched nothing (${unmatched.length})`} hint="Search for the creator and confirm, or skip." testid="section-unmatched">
              {unmatched.map(it => <MatchRow key={it.id} it={it} creator={over[it.id] || null} {...rowProps} />)}
            </Section>
          )}
        </>
      )}
      <AlertDialog open={ask} onOpenChange={setAsk}>
        <AlertDialogContent data-testid="photo-batch-confirm-dialog">
          <AlertDialogHeader><AlertDialogTitle>Confirm {eligible.length} photos?</AlertDialogTitle>
            <AlertDialogDescription>Each photo will appear on that creator's card for artists and for the creator.</AlertDialogDescription></AlertDialogHeader>
          <AlertDialogFooter><AlertDialogCancel data-testid="photo-batch-confirm-cancel">Cancel</AlertDialogCancel><AlertDialogAction onClick={confirmAll} data-testid="photo-batch-confirm-yes">Confirm {eligible.length} photos</AlertDialogAction></AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
