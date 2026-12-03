import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { CheckCircle2, Paperclip, X } from "lucide-react";
import api from "@/lib/api";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";

const TOPICS = ["My campaign", "Credits and payment", "Influencer or pages selection", "AI music video", "Show bookings", "Something else"];
const CONTACT = ["Phone call", "WhatsApp", "Email"];
const MAX_FILES = 3;
const MAX_MB = 10;
const ACCEPT = ".png,.jpg,.jpeg,.webp,.pdf";
const EMPTY = { topic: "", campaign_id: "", message: "", contact_method: "WhatsApp", website: "" };

const Label = ({ children, required }) => (
  <label className="text-xs font-bold text-slate-500 uppercase mb-1 block">{children} {required && <span className="text-pink-600">*</span>}</label>
);

function QueryForm({ onSent }) {
  const [f, setF] = useState(EMPTY);
  const [files, setFiles] = useState([]);
  const [camps, setCamps] = useState([]);
  const [busy, setBusy] = useState(false);
  const started = useRef(Date.now());
  useEffect(() => { api.get("/campaigns").then(r => setCamps(r.data || [])).catch(() => {}); }, []);

  const addFiles = (list) => {
    const next = [...files];
    for (const file of list) {
      if (next.length >= MAX_FILES) { toast.error(`Up to ${MAX_FILES} files`); break; }
      if (file.size > MAX_MB * 1024 * 1024) { toast.error(`${file.name} is larger than ${MAX_MB} MB`); continue; }
      next.push(file);
    }
    setFiles(next);
  };

  const valid = f.topic && f.message.trim().length >= 20;
  const submit = async (e) => {
    e.preventDefault();
    if (!valid) return;
    const fd = new FormData();
    Object.entries({ ...f, campaign_id: f.topic === "My campaign" ? f.campaign_id : "", started_at: started.current }).forEach(([k, v]) => fd.append(k, v));
    files.forEach(file => fd.append("files", file));
    setBusy(true);
    try {
      await api.post("/support-queries", fd, { headers: { "Content-Type": "multipart/form-data" } });
      onSent();
    } catch (err) { toast.error(err.response?.data?.detail || "Could not send your query"); }
    finally { setBusy(false); }
  };

  const inputCls = "w-full rounded-xl border border-[#EDEDF0] bg-white px-3 py-2.5 text-sm focus:outline-none focus:border-pink-300";
  return (
    <form onSubmit={submit} className="space-y-4 pt-4" data-testid="raise-query-form">
      <input type="text" name="website" value={f.website} onChange={e => setF({ ...f, website: e.target.value })} className="hidden" tabIndex={-1} autoComplete="off" aria-hidden="true" />
      <div>
        <Label required>What is this about?</Label>
        <select required className={inputCls} value={f.topic} onChange={e => setF({ ...f, topic: e.target.value })} data-testid="query-topic">
          <option value="">Select a topic</option>
          {TOPICS.map(t => <option key={t}>{t}</option>)}
        </select>
      </div>
      {f.topic === "My campaign" && (
        <div>
          <Label>Related campaign</Label>
          <select className={inputCls} value={f.campaign_id} onChange={e => setF({ ...f, campaign_id: e.target.value })} data-testid="query-campaign">
            <option value="">— None —</option>
            {camps.map(c => <option key={c.id} value={c.id}>{c.brief?.song_name || c.id.slice(0, 8)} · {new Date(c.created_at).toLocaleDateString()}</option>)}
          </select>
        </div>
      )}
      <div>
        <Label required>Your message</Label>
        <textarea required rows={5} className={inputCls} value={f.message} onChange={e => setF({ ...f, message: e.target.value })} placeholder="Tell us what you need help with" data-testid="query-message" />
        <div className={`text-[11px] mt-1 ${f.message.trim().length >= 20 ? "text-slate-400" : "text-slate-500"}`} data-testid="query-message-count">{f.message.trim().length < 20 ? `At least 20 characters (${f.message.trim().length}/20)` : `${f.message.trim().length} characters`}</div>
      </div>
      <div>
        <Label>Attach a file</Label>
        <label className="flex items-center gap-2 rounded-xl border border-dashed border-[#EDEDF0] px-3 py-3 text-sm text-slate-500 cursor-pointer hover:border-pink-300 transition-colors" data-testid="query-attach">
          <Paperclip className="w-4 h-4" /> Images, screenshots or PDF · up to {MAX_FILES} files, {MAX_MB} MB each
          <input type="file" multiple accept={ACCEPT} className="hidden" onChange={e => { addFiles([...e.target.files]); e.target.value = ""; }} data-testid="query-file-input" />
        </label>
        {files.length > 0 && (
          <div className="mt-2 space-y-1">
            {files.map((file, i) => (
              <div key={i} className="flex items-center justify-between text-xs rounded-lg border border-[#EDEDF0] px-3 py-1.5" data-testid={`query-file-${i}`}>
                <span className="truncate">{file.name}</span>
                <button type="button" onClick={() => setFiles(files.filter((_, j) => j !== i))} aria-label="Remove file"><X className="w-3.5 h-3.5 text-slate-400" /></button>
              </div>
            ))}
          </div>
        )}
      </div>
      <div>
        <Label>Best way to reach you</Label>
        <select className={inputCls} value={f.contact_method} onChange={e => setF({ ...f, contact_method: e.target.value })} data-testid="query-contact">
          {CONTACT.map(c => <option key={c}>{c}</option>)}
        </select>
      </div>
      <button type="submit" disabled={!valid || busy} className="btn-primary w-full justify-center disabled:opacity-40 disabled:cursor-not-allowed" data-testid="query-send">{busy ? "Sending…" : "Send query"}</button>
    </form>
  );
}

export default function RaiseQueryPanel({ open, onOpenChange }) {
  const [sent, setSent] = useState(false);
  const [formKey, setFormKey] = useState(0);
  const change = (v) => { onOpenChange(v); if (!v) { setSent(false); setFormKey(k => k + 1); } };
  return (
    <Sheet open={open} onOpenChange={change}>
      <SheetContent className="w-full sm:max-w-lg overflow-y-auto bg-white border-l border-[#EDEDF0]" data-testid="raise-query-panel">
        <SheetHeader><SheetTitle>Raise a Query</SheetTitle></SheetHeader>
        {sent ? (
          <div className="pt-16 text-center" data-testid="query-sent">
            <div className="w-14 h-14 rounded-full bg-[#FDEBF1] flex items-center justify-center mx-auto mb-4"><CheckCircle2 className="w-7 h-7 text-pink-600" /></div>
            <p className="font-heading font-bold text-slate-900">Query sent. Our team will get in touch with you shortly.</p>
          </div>
        ) : <QueryForm key={formKey} onSent={() => setSent(true)} />}
      </SheetContent>
    </Sheet>
  );
}
