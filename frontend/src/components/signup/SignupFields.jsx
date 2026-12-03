import { useEffect, useState } from "react";
import api from "@/lib/api";
import { getRefCookie } from "@/lib/referral";
import { PhoneE164Input, isValidE164, phoneErrorFor } from "@/components/phone/PhoneInput";
import { currencyFor } from "@/lib/countries";
import { ProfilePhotoField } from "@/components/creator/ProfilePhotoField";

export const OPTIONS = [["artist", "Artist", "I want to promote my own music"], ["business", "Label / Business", "I promote music or projects for others"], ["creator", "Creator", "I want to work with Cross Media Networks"]];
const MUSIC_LANGS = ["Punjabi", "Hindi", "Punjabi + Hindi", "English", "Haryanvi", "Bhojpuri", "Tamil", "Telugu", "Other"];
const KINDS = ["Record label", "Artist management", "Brand", "Film production", "Other"];
const RELEASES = ["1–5", "6–20", "21–50", "50+"];
const FOLLOWERS = ["under 10K", "10K–50K", "50K–200K", "200K–1M", "1M+"];
export const CONTENT = ["Music", "Comedy", "Lip-sync", "Dance", "Fashion / Lifestyle", "Vlogger", "Other"];
export const CONTENT_LANGS = ["Punjabi", "Hindi", "English", "Haryanvi", "Bhojpuri", "Tamil", "Telugu", "Marathi", "Bengali", "Gujarati", "Malayalam", "Kannada", "Urdu", "Other"];
export const CURRENCY_OPTS = [["INR", "₹"], ["AED", "AED"], ["GBP", "£"], ["USD", "$"], ["CAD", "CAD"], ["AUD", "AUD"], ["NZD", "NZD"]];

const PATH_FIELDS = {
  artist: { stage_name: "", instagram: "", music_language: "", spotify: "", youtube: "" },
  business: { company_name: "", business_kind: "", job_role: "", website: "", instagram: "", releases_per_year: "", tax_id: "" },
  creator: { profile_photo: "", instagram: "", follower_range: "", content_types: [], audience_region: "", content_languages: [], youtube: "", facebook: "", snapchat: "", rate_amount: "", rate_currency: "" },
};
const ALL_PATH_FIELDS = Object.assign({}, ...Object.values(PATH_FIELDS));

export const EMPTY_PROFILE = { path: "", name: "", email: "", password: "", phone: "", whatsapp: "", wa_same: false, phone_iso: "", na_country: "", city: "", referral_code: "", terms_accepted: false, ...ALL_PATH_FIELDS };

const Lbl = ({ children, req }) => <div className="text-xs font-bold text-slate-600 mb-1">{children}{req && <span className="text-pink-600"> *</span>}</div>;
const Err = ({ m }) => (m ? <p className="mt-1 text-xs text-red-600">{m}</p> : null);
export const Multi = ({ options, value, onChange, testid }) => (
  <div className="flex flex-wrap gap-2">
    {options.map(o => (
      <button type="button" key={o} onClick={() => onChange(value.includes(o) ? value.filter(x => x !== o) : [...value, o])}
        className={`px-3 py-1.5 rounded-full text-xs font-semibold border transition-colors ${value.includes(o) ? "bg-pink-600 text-white border-pink-600" : "border-[#EDEDF0] text-slate-600"}`} data-testid={`${testid}-${o.replace(/[^a-z]/gi, "").toLowerCase()}`}>{o}</button>
    ))}
  </div>
);
const Sel = ({ value, onChange, options, testid, placeholder = "Select" }) => (
  <select className="input-field" value={value} onChange={e => onChange(e.target.value)} data-testid={testid}><option value="">{placeholder}</option>{options.map(o => <option key={o}>{o}</option>)}</select>
);

const NA = ["US", "CA"];
export const derivedCountry = (f) => (NA.includes(f.phone_iso) ? f.na_country : f.phone_iso);

export function validateProfile(f, { withAuth }) {
  const e = {};
  if (!f.path) e.path = "Tell us what brings you here";
  if (!f.name.trim()) e.name = "Full name is required";
  if (withAuth) {
    if (!/^\S+@\S+\.\S+$/.test(f.email)) e.email = "Enter a valid email";
    if ((f.password || "").length < 8) e.password = "At least 8 characters";
  }
  if (!f.phone) e.phone = "Phone number is required"; else if (!isValidE164(f.phone)) e.phone = phoneErrorFor(f.phone);
  if (f.whatsapp && !isValidE164(f.whatsapp)) e.whatsapp = phoneErrorFor(f.whatsapp);
  if (NA.includes(f.phone_iso) && !f.na_country) e.na_country = "Choose United States or Canada";
  if (!f.terms_accepted) e.terms_accepted = "Please accept the Terms and Privacy Policy";
  if (f.path === "artist") {
    if (!f.stage_name.trim()) e.stage_name = "Artist / stage name is required";
    if (!f.instagram.trim()) e.instagram = "Instagram handle is required";
    if (!f.music_language) e.music_language = "Primary language of music is required";
  }
  if (f.path === "business" && !f.company_name.trim()) e.company_name = "Company or label name is required";
  if (f.path === "creator") {
    if (!f.profile_photo) e.profile_photo = "Profile photo is required";
    if (!f.instagram.trim()) e.instagram = "Instagram handle is required";
    else if (!/^(?!.*\.\.)(?!\.)[A-Za-z0-9._]{1,30}(?<!\.)$/.test(igHandle(f.instagram))) e.instagram = "Enter your Instagram username, like hitesh_jain98 or a link to your profile";
    if (!(parseFloat(String(f.rate_amount).replace(/,/g, "")) > 0)) e.rate_amount = "Tell us what you charge per reel";
    if (!f.follower_range) e.follower_range = "Follower count is required";
    if (!f.content_types.length) e.content_types = "Pick at least one thing you make";
    if (!f.audience_region.trim()) e.audience_region = "Tell us where most of your audience is";
  }
  return e;
}

export const igHandle = (raw) => {
  let s = (raw || "").trim();
  const m = s.match(/instagram\.com\/+([^/?#\s]+)/i);
  if (m) s = m[1];
  return s.split("?")[0].split("#")[0].replace(/^\/+|\/+$/g, "").replace(/^@+/, "").trim();
};

export function profilePayload(f) {
  const out = { path: f.path, name: f.name, phone: f.phone, whatsapp: f.whatsapp, country: derivedCountry(f), city: f.city, terms_accepted: f.terms_accepted, referral_code: (f.referral_code || "").trim().toUpperCase() };
  for (const k of Object.keys(PATH_FIELDS[f.path] || {})) out[k] = f[k];
  if (f.path === "creator") { out.instagram = igHandle(f.instagram); out.rate_currency = currencyFor(derivedCountry(f)); }
  return out;
}

function AboutArtist({ f, set, inp, errors }) {
  return (
    <div className="grid sm:grid-cols-2 gap-3">
      <div><Lbl req>Artist / stage name</Lbl>{inp("stage_name", "Stage name")}<Err m={errors.stage_name} /></div>
      <div><Lbl req>Instagram handle</Lbl>{inp("instagram", "@handle")}<Err m={errors.instagram} /></div>
      <div><Lbl req>Primary language of music</Lbl><Sel value={f.music_language} onChange={v => set("music_language", v)} options={MUSIC_LANGS} testid="signup-music_language" /><Err m={errors.music_language} /></div>
      <div><Lbl>Spotify artist link</Lbl>{inp("spotify", "https://")}</div>
      <div><Lbl>YouTube channel link</Lbl>{inp("youtube", "https://")}</div>
    </div>
  );
}

function AboutBusiness({ f, set, inp, errors }) {
  return (
    <div className="grid sm:grid-cols-2 gap-3">
      <div><Lbl req>Company or label name</Lbl>{inp("company_name", "Company")}<Err m={errors.company_name} /></div>
      <div><Lbl>What kind?</Lbl><Sel value={f.business_kind} onChange={v => set("business_kind", v)} options={KINDS} testid="signup-business_kind" /></div>
      <div><Lbl>Your role there</Lbl>{inp("job_role", "e.g. Marketing Head")}</div>
      <div><Lbl>Website</Lbl>{inp("website", "https://")}</div>
      <div><Lbl>Instagram handle</Lbl>{inp("instagram", "@handle")}</div>
      <div><Lbl>Releases handled per year</Lbl><Sel value={f.releases_per_year} onChange={v => set("releases_per_year", v)} options={RELEASES} testid="signup-releases_per_year" /></div>
      <div><Lbl>{derivedCountry(f) === "IN" ? "GSTIN (optional)" : "Tax ID / VAT number (optional)"}</Lbl>{inp("tax_id", "")}</div>
    </div>
  );
}

export function RateField({ currency, amount, error }) {
  return (
    <div data-testid="rate-field">
      <Lbl req>What do you charge per reel? This is your asking rate — we will confirm it with you before you go live.</Lbl>
      <div className="flex gap-2 sm:w-1/2">
        <span className="input-field !w-24 flex items-center justify-center font-bold text-slate-700 bg-slate-50" data-testid="signup-rate_currency">{currency}</span>
        {amount}
      </div>
      <Err m={error} />
    </div>
  );
}

function AboutCreator({ f, set, inp, errors }) {
  return (
    <div className="space-y-3">
      <ProfilePhotoField value={f.profile_photo} onChange={v => set("profile_photo", v)} name={f.name} handle={f.instagram} error={errors.profile_photo} testid="signup-profile_photo" />
      <div className="grid sm:grid-cols-2 gap-3">
        <div><Lbl req>Instagram handle</Lbl>{inp("instagram", "@handle")}<Err m={errors.instagram} /></div>
        <div><Lbl req>Follower count</Lbl><Sel value={f.follower_range} onChange={v => set("follower_range", v)} options={FOLLOWERS} testid="signup-follower_range" /><Err m={errors.follower_range} /></div>
      </div>
      <div><Lbl req>What do you make?</Lbl><Multi options={CONTENT} value={f.content_types} onChange={v => set("content_types", v)} testid="signup-content" /><Err m={errors.content_types} /></div>
      <div><Lbl req>Where is most of your audience?</Lbl>{inp("audience_region", "City or region")}<Err m={errors.audience_region} /></div>
      <div><Lbl>Content language</Lbl><Multi options={CONTENT_LANGS} value={f.content_languages} onChange={v => set("content_languages", v)} testid="signup-clang" /></div>
      <div className="grid sm:grid-cols-3 gap-3">
        <div><Lbl>YouTube channel</Lbl>{inp("youtube", "https://")}</div>
        <div><Lbl>Facebook page</Lbl>{inp("facebook", "https://")}</div>
        <div><Lbl>Snapchat handle</Lbl>{inp("snapchat", "@handle")}</div>
      </div>
      <RateField currency={currencyFor(derivedCountry(f))} error={errors.rate_amount} amount={inp("rate_amount", "Amount", { inputMode: "decimal" })} />
    </div>
  );
}

const NaChoice = ({ value, onChange, error }) => (
  <div className="mt-2 rounded-xl border border-[#EDEDF0] bg-white px-3 py-2" role="radiogroup" data-testid="signup-na-choice">
    <div className="text-xs font-bold text-slate-600 mb-1">United States or Canada?<span className="text-pink-600"> *</span></div>
    <div className="flex gap-4 text-sm">
      {[["US", "United States"], ["CA", "Canada"]].map(([k, l]) => (
        <label key={k} className="flex items-center gap-1.5 cursor-pointer"><input type="radio" name="na_country" checked={value === k} onChange={() => onChange(k)} data-testid={`signup-na-${k.toLowerCase()}`} />{l}</label>
      ))}
    </div>
    <Err m={error} />
  </div>
);

function ReferralField({ value, onChange }) {
  const [prog, setProg] = useState(null);
  const [check, setCheck] = useState(null);
  useEffect(() => {
    api.get("/referrals/program").then(r => setProg(r.data)).catch(() => setProg({ enabled: false }));
    if (!value) {
      const c = (new URLSearchParams(window.location.search).get("ref") || getRefCookie() || "").toUpperCase();
      if (c) { onChange(c); }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    const c = (value || "").trim().toUpperCase();
    if (!c) { setCheck(null); return undefined; }
    const t = setTimeout(() => { api.get("/referrals/check", { params: { code: c } }).then(r => setCheck(r.data)).catch(() => setCheck(null)); }, 350);
    return () => clearTimeout(t);
  }, [value]);
  if (!prog?.enabled) return null;
  return (
    <div data-testid="signup-referral">
      <Lbl>Referral code (optional)</Lbl>
      <input className="input-field font-mono uppercase" placeholder="e.g. CROSS7K2" maxLength={12} value={value} onChange={e => onChange(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""))} data-testid="signup-referral_code" />
      {check?.valid && <p className="mt-1 text-xs font-semibold text-emerald-700" data-testid="signup-referral-applied">Referred by {check.code}{check.new_user_credits > 0 ? ` — you'll get ${check.new_user_credits} credits` : ""}.</p>}
      {check && !check.valid && <p className="mt-1 text-xs text-red-600" data-testid="signup-referral-invalid">{check.message}</p>}
    </div>
  );
}

const ABOUT = { artist: ["About you", AboutArtist], business: ["About your company", AboutBusiness], creator: ["About your channel", AboutCreator] };

export default function SignupFields({ f, setF, errors, withAuth, emailLocked, referral = true, fixedPath = false }) {
  const set = (k, v) => setF(p => ({ ...p, [k]: v }));
  const choosePath = (path) => setF(p => (p.path === path ? p : { ...p, ...ALL_PATH_FIELDS, content_types: [], content_languages: [], path }));
  const setPhoneIso = (iso) => setF(p => (p.phone_iso === iso ? p : { ...p, phone_iso: iso, na_country: NA.includes(iso) && NA.includes(p.phone_iso) ? p.na_country : "", rate_currency: "" }));
  const setPhone = (v) => setF(p => ({ ...p, phone: v, whatsapp: p.wa_same ? v : p.whatsapp }));
  const inp = (k, ph, extra = {}) => <input className="input-field" placeholder={ph} value={f[k]} onChange={e => set(k, e.target.value)} data-testid={`signup-${k}`} {...extra} />;
  const [title, About] = ABOUT[f.path] || [];
  return (
    <div className="space-y-4">
      {!fixedPath && <div>
        <Lbl req>What brings you here?</Lbl>
        <div className="grid md:grid-cols-3 gap-2" role="radiogroup">
          {OPTIONS.map(([k, l, sub]) => (
            <button type="button" role="radio" aria-checked={f.path === k} key={k} onClick={() => choosePath(k)}
              className={`text-left p-4 rounded-2xl border-2 transition-colors ${f.path === k ? "border-pink-500 bg-pink-50" : "border-[#EDEDF0] hover:border-pink-200"}`} data-testid={`signup-path-${k}`}>
              <div className="font-heading font-bold text-slate-900">{l}</div><div className="text-xs text-slate-500 mt-0.5">{sub}</div>
            </button>
          ))}
        </div>
        <Err m={errors.path} />
      </div>}
      <div className="grid sm:grid-cols-2 gap-3">
        <div><Lbl req>Full name</Lbl>{inp("name", "Your name")}<Err m={errors.name} /></div>
        {(withAuth || emailLocked) && <div><Lbl req>Email</Lbl>{inp("email", "you@example.com", { type: "email", disabled: emailLocked, className: `input-field ${emailLocked ? "bg-slate-50 text-slate-500" : ""}` })}<Err m={errors.email} /></div>}
      </div>
      <div className="grid sm:grid-cols-2 gap-3">
        <div>
          <Lbl req>Phone</Lbl><PhoneE164Input value={f.phone} onChange={setPhone} onCountry={setPhoneIso} testid="signup-phone" showError={!errors.phone} /><Err m={errors.phone} />
          {NA.includes(f.phone_iso) && <NaChoice value={f.na_country} onChange={v => setF(p => ({ ...p, na_country: v, rate_currency: "" }))} error={errors.na_country} />}
        </div>
        <div>
          <Lbl>WhatsApp number</Lbl>
          {f.wa_same ? <div className="h-11 px-3 rounded-xl border border-[#EDEDF0] bg-slate-50 flex items-center text-sm text-slate-500" data-testid="signup-whatsapp-same">{f.phone || "Same as phone"}</div>
            : <PhoneE164Input value={f.whatsapp} onChange={v => set("whatsapp", v)} testid="signup-whatsapp" showError={!errors.whatsapp} />}
          <label className="flex items-center gap-2 text-xs text-slate-600 mt-1.5 cursor-pointer"><input type="checkbox" checked={f.wa_same} onChange={e => setF(p => ({ ...p, wa_same: e.target.checked, whatsapp: e.target.checked ? p.phone : "" }))} data-testid="signup-wa-same" />Same as my phone number</label>
          <Err m={errors.whatsapp} />
        </div>
      </div>
      <div className="grid sm:grid-cols-2 gap-3">
        <div><Lbl>City</Lbl>{inp("city", "Your city")}</div>
        {withAuth && <div><Lbl req>Password</Lbl>{inp("password", "At least 8 characters", { type: "password" })}<Err m={errors.password} /></div>}
      </div>

      {About && (
        <div key={f.path} className="pt-4 border-t border-[#EDEDF0] space-y-3 animate-in fade-in slide-in-from-top-1 duration-300" data-testid={`signup-block-${f.path}`}>
          <h3 className="font-heading font-bold text-slate-900">{title}</h3>
          <About f={f} set={set} inp={inp} errors={errors} />
        </div>
      )}

      {referral && <ReferralField value={f.referral_code} onChange={v => set("referral_code", v)} />}

      <label className="flex items-start gap-2 text-sm cursor-pointer" data-testid="signup-terms">
        <input type="checkbox" className="mt-1" checked={f.terms_accepted} onChange={e => set("terms_accepted", e.target.checked)} />
        <span>{f.path === "creator"
          ? <>I agree to the <a href="/terms" target="_blank" rel="noopener noreferrer" className="text-pink-600 underline">Terms</a>, <a href="/creator-terms" target="_blank" rel="noopener noreferrer" className="text-pink-600 underline">Creator Agreement</a> and <a href="/privacy" target="_blank" rel="noopener noreferrer" className="text-pink-600 underline">Privacy Policy</a></>
          : <>I agree to the <a href="/terms" target="_blank" rel="noopener noreferrer" className="text-pink-600 underline">Terms</a> and <a href="/privacy" target="_blank" rel="noopener noreferrer" className="text-pink-600 underline">Privacy Policy</a></>} <span className="text-pink-600">*</span></span>
      </label>
      <Err m={errors.terms_accepted} />
    </div>
  );
}
