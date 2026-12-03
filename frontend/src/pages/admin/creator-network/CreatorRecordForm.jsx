import { useState } from "react";
import { toast } from "sonner";
import api, { formatErr } from "@/lib/api";
import { PhoneE164Input } from "@/components/phone/PhoneInput";
import { ProfilePhotoField } from "@/components/creator/ProfilePhotoField";
import { AdvanceToggle } from "@/components/admin/AdvanceToggle";
import { CONTENT, CONTENT_LANGS, CURRENCY_OPTS, Multi } from "@/components/signup/SignupFields";

const L = ({ children, req }) => <div className="text-xs font-bold text-slate-600 mb-1">{children}{req && <span className="text-pink-600"> *</span>}</div>;
const EMPTY = { full_name: "", phone: "", whatsapp: "", email: "", city: "", instagram_handle: "", follower_count: "", content_types: [], audience_location: "",
  languages: [], youtube: "", facebook: "", snapchat: "", rate_per_reel: "", currency: "", profile_photo: "", internal_notes: "" };

export const fromRecord = (r) => ({ ...EMPTY, full_name: r.name || "", phone: r.phone || "", whatsapp: r.whatsapp || "", email: r.email || "", city: r.city || "",
  instagram_handle: r.instagram || "", follower_count: r.follower_count != null ? String(r.follower_count) : r.follower_range || "", content_types: r.content_types || [],
  audience_location: r.audience_region || "", languages: r.content_languages || [], youtube: r.youtube || "", facebook: r.facebook || "", snapchat: r.snapchat || "",
  rate_per_reel: r.rate_amount || "", currency: r.rate_currency || "", profile_photo: r.profile_photo || "", internal_notes: r.internal_notes || "" });

export function CreatorRecordForm({ record, onSaved }) {
  const [f, setF] = useState(record ? fromRecord(record) : EMPTY);
  const [busy, setBusy] = useState(false);
  const set = (k, v) => setF(p => ({ ...p, [k]: v }));
  const inp = (k, ph = "") => <input className="input-field" placeholder={ph} value={f[k]} onChange={e => set(k, e.target.value)} data-testid={`cr-${k}`} />;
  const submit = async () => {
    setBusy(true);
    try {
      if (record) await api.put(`/admin/creators/records/${record.id}`, f); else await api.post("/admin/creators/records", f);
      toast.success(record ? "Creator updated" : "Creator added"); onSaved();
    } catch (e) { toast.error(formatErr(e.response?.data?.detail) || "Could not save"); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-3" data-testid="creator-record-form">
      {record?.id && <AdvanceToggle creatorId={record.id} />}
      <ProfilePhotoField value={f.profile_photo} onChange={v => set("profile_photo", v)} name={f.full_name} handle={f.instagram_handle} testid="cr-photo" />
      <div className="grid sm:grid-cols-2 gap-3">
        <div><L req>Full name</L>{inp("full_name")}</div>
        <div><L>Email</L>{inp("email", "Optional")}</div>
        <div><L req>Phone</L><PhoneE164Input value={f.phone} onChange={v => set("phone", v)} testid="cr-phone" /></div>
        <div><L>WhatsApp number</L><PhoneE164Input value={f.whatsapp} onChange={v => set("whatsapp", v)} testid="cr-whatsapp" /></div>
        <div><L>City</L>{inp("city")}</div>
        <div><L req>Instagram handle</L>{inp("instagram_handle", "@handle")}</div>
        <div><L req>Follower count</L>{inp("follower_count", "e.g. 45000")}<p className="text-[11px] text-slate-400 mt-0.5">Entered by our team — not live Instagram data.</p></div>
        <div><L req>Where is most of your audience?</L>{inp("audience_location")}</div>
      </div>
      <div><L req>What do you make?</L><Multi options={CONTENT} value={f.content_types} onChange={v => set("content_types", v)} testid="cr-content_types" /></div>
      <div><L>Content language</L><Multi options={CONTENT_LANGS} value={f.languages} onChange={v => set("languages", v)} testid="cr-languages" /></div>
      <div className="grid sm:grid-cols-3 gap-3">
        <div><L>YouTube</L>{inp("youtube")}</div><div><L>Facebook</L>{inp("facebook")}</div><div><L>Snapchat</L>{inp("snapchat")}</div>
      </div>
      <div className="grid grid-cols-[1fr_auto] gap-3">
        <div><L>Rate per reel (indicative)</L>{inp("rate_per_reel", "e.g. 3500")}</div>
        <div><L>Currency</L><select className="input-field" value={f.currency} onChange={e => set("currency", e.target.value)} data-testid="cr-currency"><option value="">Auto</option>{CURRENCY_OPTS.map(([c]) => <option key={c} value={c}>{c}</option>)}</select></div>
      </div>
      <div><L>Internal notes (admin only — never shown to the creator or artists)</L><textarea className="input-field min-h-[70px]" value={f.internal_notes} onChange={e => set("internal_notes", e.target.value)} data-testid="cr-internal_notes" /></div>
      <button type="button" disabled={busy} onClick={submit} className="btn-primary w-full justify-center disabled:opacity-60" data-testid="cr-save">{busy ? "Saving…" : record ? "Save changes" : "Add creator"}</button>
    </div>
  );
}
