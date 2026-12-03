import { useMemo, useState } from "react";
import api from "@/lib/api";
import ModalShell from "./enquiry/ModalShell";
import { Field, TextInput, Select, Chips, PhoneInput, DateInput, TextArea, validatePhone, validateEmail, isUrlLike, ensureFutureDate, useDraft } from "./enquiry/fields";
import { DETECTED_COUNTRY } from "@/components/phone/PhoneInput";
import { OtherCountryChip } from "@/lib/countries";
import { useEffect } from "react";

const LANGUAGES = ["Punjabi", "Hindi", "English", "Haryanvi", "Bhojpuri", "Other"];
const GENRES = ["Pop", "Hip-hop / Rap", "Romantic", "Sad", "Party / Dance", "Folk", "Devotional", "Other"];
const GOALS = ["More streams", "More followers", "More reels using my song", "Show bookings", "Brand deals", "Build my name in the industry"];
const REGIONS = ["Punjab", "Delhi NCR", "Mumbai", "Rest of India", "UK", "Canada", "Worldwide"];
const START_WHEN = ["Immediately", "Within 2 weeks", "Within a month", "Just planning ahead"];
const RELEASE_STATUS = ["Already released", "Releasing soon", "Still unreleased"];

const DRAFT_KEY = "cm_hlc_promotion_v1";

export default function PromotionEnquiryModal({ cfg, onClose }) {
  const budgets = cfg?.promotion_budgets || [];
  const channels = cfg?.promotion_channels || [];

  const [form, setForm, clearDraft] = useDraft(DRAFT_KEY, {
    song_title: "", artist_name: "", release_status: "", release_date: "",
    song_link: "", language: "", genre: "",
    channels: {}, // {channel_key: [options]}
    goal: "", regions: [], budget: "", start_when: "",
    name: "", phone: "", phone_country: DETECTED_COUNTRY, email: "", instagram: "", message: "",
    consent: false,
    privacy: false,
    started_at: Date.now(),
    website: "",
  });
  const [step, setStep] = useState(1);
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [success, setSuccess] = useState(false);

  // Prefill from logged-in artist profile
  useEffect(() => {
    (async () => {
      try {
        const r = await api.get("/me").catch(() => null);
        const u = r?.data;
        if (u && !form._restored) {
          setForm({ ...form, name: form.name || u.name || "", email: form.email || u.email || "", phone: form.phone || "", instagram: form.instagram || u.instagram_handle || "" });
        }
      } catch (_) {}
    })();
    // eslint-disable-next-line
  }, []);

  const update = (patch) => setForm({ ...form, ...patch });

  const dirty = useMemo(() => Object.entries(form).some(([k, v]) => {
    if (["started_at", "website", "_restored"].includes(k)) return false;
    if (Array.isArray(v)) return v.length > 0;
    if (typeof v === "object" && v !== null) return Object.keys(v).length > 0;
    return v !== "" && v !== false;
  }), [form]);

  const validateStep1 = () => {
    const e = {};
    if (!form.song_title.trim()) e.song_title = "Enter your song title";
    else if (isUrlLike(form.song_title)) e.song_title = "Enter a title, not a link";
    if (!form.artist_name.trim()) e.artist_name = "Enter the artist name";
    else if (isUrlLike(form.artist_name)) e.artist_name = "Enter a name, not a link";
    if (!form.release_status) e.release_status = "Pick a release status";
    if (form.release_status === "Releasing soon") {
      const d = ensureFutureDate(form.release_date);
      if (!d.ok) e.release_date = d.error;
    }
    if (form.release_status === "Already released" && !form.song_link.trim()) e.song_link = "Share a link to the song";
    if (!form.language) e.language = "Pick a language";
    if (!form.genre) e.genre = "Pick a genre";
    setErrors(e);
    return Object.keys(e).length === 0;
  };

  const anyChannelPicked = () => {
    for (const key of Object.keys(form.channels || {})) {
      if ((form.channels[key] || []).length > 0) return true;
    }
    return false;
  };

  const validateStep2 = () => {
    const e = {};
    if (!anyChannelPicked()) e.channels = "Pick at least one option from any channel";
    if (!form.goal) e.goal = "Pick your main goal";
    if (!form.budget) e.budget = "Pick a budget range";
    setErrors(e);
    return Object.keys(e).length === 0;
  };

  const validateStep3 = () => {
    const e = {};
    if (!form.name.trim()) e.name = "Enter your name";
    const p = validatePhone(form.phone, form.phone_country);
    if (!p.ok) e.phone = p.error;
    const em = validateEmail(form.email);
    if (!em.ok) e.email = em.error;
    if (!form.consent) e.consent = "Please agree so we can contact you";
    if (!form.privacy) e.privacy = "Please agree to the Privacy Policy";
    setErrors(e);
    return { ok: Object.keys(e).length === 0, phoneE164: p.ok ? p.e164 : null };
  };

  const next = () => {
    if (step === 1 && !validateStep1()) return;
    if (step === 2 && !validateStep2()) return;
    setStep(step + 1);
  };
  const back = () => setStep(Math.max(1, step - 1));

  const submit = async () => {
    const v = validateStep3();
    if (!v.ok) return;
    setSubmitting(true);
    const channelAnswers = {};
    channels.forEach(c => {
      const picked = form.channels[c.key] || [];
      if (picked.length) channelAnswers[c.title] = picked;
    });
    const answers = {
      "Song / release title": form.song_title,
      "Artist name": form.artist_name,
      "Release status": form.release_status,
      ...(form.release_status === "Releasing soon" ? { "Release date": form.release_date } : {}),
      ...(form.release_status === "Already released" ? { "Link to the song": form.song_link } : {}),
      "Language": form.language,
      "Genre": form.genre,
      "Channels": channelAnswers,
      "Main goal": form.goal,
      "Who you want to reach": form.regions,
      "Budget range": form.budget,
      "When to start": form.start_when,
      "Instagram handle": form.instagram,
      "Message": form.message,
    };
    try {
      await api.post("/public/home-enquiries", {
        kind: "promotion",
        answers,
        files: [],
        contact: { name: form.name, phone: v.phoneE164, email: form.email },
        phone_country: form.phone_country,
        website: form.website,
        started_at: form.started_at,
        page_url: window.location.href,
        referrer: document.referrer,
        privacy_accepted: form.privacy,
      });
      clearDraft();
      setSuccess(true);
    } catch (e) {
      const msg = e?.response?.data?.detail || "Could not send. Please try again.";
      alert(msg);
    } finally {
      setSubmitting(false);
    }
  };

  if (success) {
    return (
      <ModalShell title="Got it!" step={3} totalSteps={3} isDirty={false} onClose={onClose} onBack={() => {}} nextDisabled onSubmit={onClose} submitLabel="Close" backDisabled>
        <div className="hlc-success">
          <div className="hlc-success-check">✓</div>
          <h4>Got it. Our team will reach you within 24 hours on WhatsApp.</h4>
          <p>Thanks for sharing the details — we're already reading them.</p>
        </div>
      </ModalShell>
    );
  }

  const nextDisabled = (step === 1 && (!form.song_title || !form.artist_name || !form.release_status || !form.language || !form.genre)) ||
    (step === 2 && (!anyChannelPicked() || !form.goal || !form.budget)) ||
    (step === 3 && (!form.name || !form.phone || !form.email || !form.consent || !form.privacy));

  return (
    <ModalShell
      title={cfg.cards?.promotion?.title || "Need Promotion?"}
      subtitle="Takes under 2 minutes."
      step={step} totalSteps={3} isDirty={dirty}
      onClose={() => { onClose?.(); }}
      onBack={back} onNext={next} onSubmit={submit}
      nextDisabled={nextDisabled} submitting={submitting}
      backDisabled={step === 1} submitLabel="Send My Enquiry"
      dataTestId="promotion-modal"
    >
      {/* Honeypot */}
      <input type="text" tabIndex={-1} autoComplete="off" value={form.website} onChange={(e) => update({ website: e.target.value })} className="hlc-honeypot" aria-hidden="true" />

      {step === 1 && (
        <>
          <Field label="Song / release title" required error={errors.song_title}>
            <TextInput value={form.song_title} onChange={(v) => update({ song_title: v })} error={errors.song_title} maxLength={120} dataTestId="prom-song-title" />
          </Field>
          <Field label="Artist name" required error={errors.artist_name}>
            <TextInput value={form.artist_name} onChange={(v) => update({ artist_name: v })} error={errors.artist_name} maxLength={120} dataTestId="prom-artist-name" />
          </Field>
          <Field label="Release status" required error={errors.release_status}>
            <Chips options={RELEASE_STATUS} value={form.release_status} onChange={(v) => update({ release_status: v })} dataTestId="prom-release-status" />
          </Field>
          {form.release_status === "Releasing soon" && (
            <Field label="Release date" required error={errors.release_date}>
              <DateInput value={form.release_date} onChange={(v) => update({ release_date: v })} error={errors.release_date} dataTestId="prom-release-date" />
            </Field>
          )}
          {form.release_status === "Already released" && (
            <Field label="Link to the song" required error={errors.song_link} helper="YouTube, Instagram, any streaming app, Google Drive">
              <TextInput value={form.song_link} onChange={(v) => update({ song_link: v })} error={errors.song_link} dataTestId="prom-song-link" />
            </Field>
          )}
          <Field label="Language" required error={errors.language}>
            <Select value={form.language} onChange={(v) => update({ language: v })} options={LANGUAGES} dataTestId="prom-language" />
          </Field>
          <Field label="Genre" required error={errors.genre}>
            <Select value={form.genre} onChange={(v) => update({ genre: v })} options={GENRES} dataTestId="prom-genre" />
          </Field>
        </>
      )}

      {step === 2 && (
        <>
          <div className="hlc-channels">
            {channels.map((c) => {
              const picked = form.channels[c.key] || [];
              const open = c.key in form.channels;
              return (
                <div key={c.key} className={`hlc-channel ${open ? "is-open" : ""}`}>
                  <button type="button" className="hlc-channel-head" onClick={() => {
                    const next = { ...form.channels };
                    if (open) delete next[c.key];
                    else next[c.key] = [];
                    update({ channels: next });
                  }} data-testid={`prom-channel-${c.key}`}>
                    <span>{c.title}</span>
                    <span className="hlc-channel-count">{picked.length ? `${picked.length} picked` : "+"}</span>
                  </button>
                  {open && (
                    <div className="hlc-channel-body">
                      {c.options.map(o => {
                        const on = picked.includes(o);
                        return (
                          <label key={o} className={`hlc-check ${on ? "is-on" : ""}`}>
                            <input type="checkbox" checked={on} onChange={() => {
                              const nextOpts = on ? picked.filter(x => x !== o) : [...picked, o];
                              update({ channels: { ...form.channels, [c.key]: nextOpts } });
                            }} />
                            <span>{o}</span>
                          </label>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
          {errors.channels ? <div className="hlc-error">{errors.channels}</div> : null}

          <Field label="Your main goal" required error={errors.goal}>
            <Chips options={GOALS} value={form.goal} onChange={(v) => update({ goal: v })} dataTestId="prom-goal" />
          </Field>
          <Field label="Who do you want to reach">
            <Chips options={[...REGIONS, ...(form.regions || []).filter(x => !REGIONS.includes(x))]} multi value={form.regions} onChange={(v) => update({ regions: v })} dataTestId="prom-regions" />
            <div className="mt-2"><OtherCountryChip testid="prom-other-country" onAdd={n => update({ regions: (form.regions || []).includes(n) ? form.regions : [...(form.regions || []), n] })} /></div>
          </Field>
          <Field label="Budget range" required error={errors.budget} helper="This is your campaign budget. Ad spend, if your plan needs it, is quoted separately.">
            <Select value={form.budget} onChange={(v) => update({ budget: v })} options={budgets} dataTestId="prom-budget" />
          </Field>
          <Field label="When do you want to start">
            <Chips options={START_WHEN} value={form.start_when} onChange={(v) => update({ start_when: v })} dataTestId="prom-start" />
          </Field>
        </>
      )}

      {step === 3 && (
        <>
          <Field label="Full name" required error={errors.name}>
            <TextInput value={form.name} onChange={(v) => update({ name: v })} error={errors.name} dataTestId="prom-name" />
          </Field>
          <Field label="Phone / WhatsApp" required error={errors.phone}>
            <PhoneInput value={form.phone} onChange={(v) => update({ phone: v })} country={form.phone_country} onCountryChange={(v) => update({ phone_country: v })} error={errors.phone} />
          </Field>
          <Field label="Email" required error={errors.email}>
            <TextInput type="email" value={form.email} onChange={(v) => update({ email: v })} error={errors.email} dataTestId="prom-email" />
          </Field>
          <Field label="Instagram handle">
            <TextInput value={form.instagram} onChange={(v) => update({ instagram: v })} placeholder="@yourhandle" dataTestId="prom-insta" />
          </Field>
          <Field label="Anything else we should know">
            <TextArea value={form.message} onChange={(v) => update({ message: v })} maxLength={300} dataTestId="prom-message" />
          </Field>
          <label className={`hlc-consent ${errors.consent ? "has-error" : ""}`}>
            <input type="checkbox" checked={form.consent} onChange={(e) => update({ consent: e.target.checked })} data-testid="prom-consent" />
            <span>I agree that Cross Media Networks can contact me on this phone number and email about this enquiry.</span>
          </label>
          {errors.consent ? <div className="hlc-error">{errors.consent}</div> : null}
          <label className={`hlc-consent ${errors.privacy ? "has-error" : ""}`}>
            <input type="checkbox" checked={form.privacy} onChange={(e) => update({ privacy: e.target.checked })} data-testid="prom-privacy" />
            <span>I agree to the <a href="/privacy" target="_blank" rel="noopener noreferrer" style={{ textDecoration: "underline" }} data-testid="prom-privacy-link">Privacy Policy</a></span>
          </label>
          {errors.privacy ? <div className="hlc-error">{errors.privacy}</div> : null}
        </>
      )}
    </ModalShell>
  );
}
