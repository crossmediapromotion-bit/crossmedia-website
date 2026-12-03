import { useEffect, useMemo, useState } from "react";
import api from "@/lib/api";
import ModalShell from "./enquiry/ModalShell";
import {
  Field, TextInput, Select, Chips, ChoiceCards, PhoneInput, DateInput, TextArea,
  FileUpload, validatePhone, validateEmail, isUrlLike, ensureFutureDate, useDraft,
} from "./enquiry/fields";
import { DETECTED_COUNTRY } from "@/components/phone/PhoneInput";

const LANGUAGES = ["Punjabi", "Hindi", "English", "Haryanvi", "Bhojpuri", "Other"];
const OWNERSHIP = ["I own it completely", "My label owns it", "Co-owned with another artist or producer", "Not sure"];
const REAL_LOOK = ["Photoreal — like it was filmed", "Cinematic but stylised", "Fully illustrated / animated", "Not sure, suggest something"];
const MOODS = ["Romantic", "Sad", "Party", "Aggressive / Rap", "Devotional", "Cinematic", "Retro", "Street", "Nature", "Dreamy"];
const SETTINGS = ["Punjab village", "City streets", "Club / party", "Desert", "Mountains", "Studio / performance", "Abstract — no real place", "I'll describe it below"];
const LENGTHS = ["Full song", "60 seconds", "30 seconds", "15 second teaser"];
const WHERE_POST = ["YouTube (16:9)", "Instagram Reels (9:16)", "Both"];
const LYRICS = ["Yes", "No", "Only the hook"];
const FACES_CHOICES = [
  "No — keep it visual, no recognisable faces",
  "Yes — me, the artist",
  "Yes — me and other people",
  "Not sure yet",
];

const DRAFT_KEY = "cm_hlc_aivideo_v1";

export default function AIVideoEnquiryModal({ cfg, onClose }) {
  const budgets = cfg?.ai_video_budgets || [];
  const types = cfg?.ai_video_types || [];

  const [form, setForm, clearDraft] = useDraft(DRAFT_KEY, {
    song_title: "", artist_name: "", release_date: "", release_tbd: false,
    ownership: "", label_name: "", song_link: "", audio_file: null, language: "",
    rights_confirm: false,
    video_type: "", real_look: "", moods: [], settings: [], length: "", where_post: [],
    lyrics: "", concept: "", refs: ["", "", ""], deliver_by: "", budget: "",
    faces: "", photo_files: [], who_else: "", face_consent_self: false, face_consent_others: false,
    name: "", phone: "", phone_country: DETECTED_COUNTRY, email: "", instagram: "", message: "", consent: false, privacy: false,
    started_at: Date.now(), website: "",
  });

  const [step, setStep] = useState(1);
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [success, setSuccess] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const r = await api.get("/me").catch(() => null);
        const u = r?.data;
        if (u && !form._restored) {
          setForm({ ...form, name: form.name || u.name || "", email: form.email || u.email || "", instagram: form.instagram || u.instagram_handle || "" });
        }
      } catch (_) {}
    })();
    // eslint-disable-next-line
  }, []);

  const update = (patch) => setForm({ ...form, ...patch });

  const dirty = useMemo(() => Object.entries(form).some(([k, v]) => {
    if (["started_at", "website", "_restored"].includes(k)) return false;
    if (Array.isArray(v)) return v.some(x => x !== "" && x !== null);
    return v !== "" && v !== false && v !== null;
  }), [form]);

  const validateStep1 = () => {
    const e = {};
    if (!form.song_title.trim()) e.song_title = "Enter your song title";
    else if (isUrlLike(form.song_title)) e.song_title = "Enter a title, not a link";
    if (!form.artist_name.trim()) e.artist_name = "Enter the artist name";
    else if (isUrlLike(form.artist_name)) e.artist_name = "Enter a name, not a link";
    if (!form.release_tbd) {
      const d = ensureFutureDate(form.release_date);
      if (!d.ok) e.release_date = d.error;
    }
    if (!form.ownership) e.ownership = "Pick who owns this song";
    if ((form.ownership === "My label owns it" || form.ownership === "Co-owned with another artist or producer") && !form.label_name.trim()) e.label_name = "Enter the label or co-owner";
    if (!form.song_link.trim() && !form.audio_file) e.song_link = "Share a link or upload the audio";
    if (!form.language) e.language = "Pick a language";
    if (!form.rights_confirm) e.rights_confirm = "Please confirm rights to continue";
    setErrors(e);
    return Object.keys(e).length === 0;
  };

  const validateStep2 = () => {
    const e = {};
    if (!form.video_type) e.video_type = "Pick what you want made";
    if (!form.real_look) e.real_look = "Pick a style";
    if (!form.budget) e.budget = "Pick a budget range";
    if (!form.faces) e.faces = "Tell us about faces in the video";
    if (form.faces === "Yes — me, the artist" || form.faces === "Yes — me and other people") {
      if ((form.photo_files || []).length < 3) e.photo_files = "Add at least 3 reference photos";
    }
    if (form.faces === "Yes — me, the artist" && !form.face_consent_self) e.face_consent_self = "Please confirm consent to use your face";
    if (form.faces === "Yes — me and other people") {
      if (!form.who_else.trim()) e.who_else = "Name the other people and their role";
      if (!form.face_consent_others) e.face_consent_others = "Written consent is required to generate other people's faces";
    }
    if (form.deliver_by) {
      const d = ensureFutureDate(form.deliver_by);
      if (!d.ok) e.deliver_by = d.error;
    }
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
    const files = [];
    (form.photo_files || []).forEach(f => files.push({ ...f, _tag: "reference_photo" }));
    if (form.audio_file) files.push({ ...form.audio_file, _tag: "song_audio" });
    const refs = (form.refs || []).filter(x => x && x.trim());
    const answers = {
      "Song title": form.song_title,
      "Artist name": form.artist_name,
      "Release date": form.release_tbd ? "Not decided yet" : form.release_date,
      "Who owns this song?": form.ownership,
      ...(form.label_name ? { "Label / co-owner": form.label_name } : {}),
      ...(form.song_link ? { "Link to the song": form.song_link } : {}),
      "Language": form.language,
      "What you want made": form.video_type,
      "How real should it look": form.real_look,
      "Mood of the video": form.moods,
      "Where should it be set": form.settings,
      "Length": form.length,
      "Where will you post it": form.where_post,
      "Lyrics on screen": form.lyrics,
      "Concept notes": form.concept,
      "Reference links": refs,
      "Deliver by": form.deliver_by,
      "Budget range": form.budget,
      "Faces in the video": form.faces,
      ...(form.who_else ? { "Who else appears": form.who_else } : {}),
      "Instagram handle": form.instagram,
      "Message": form.message,
    };
    try {
      await api.post("/public/home-enquiries", {
        kind: "ai_video",
        answers,
        files,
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
      <ModalShell title="Brief received" step={3} totalSteps={3} isDirty={false} onClose={onClose} onBack={() => {}} nextDisabled onSubmit={onClose} submitLabel="Close" backDisabled>
        <div className="hlc-success">
          <div className="hlc-success-check">✓</div>
          <h4>Got it. Our team will reach you within 24 hours on WhatsApp with a concept and quote.</h4>
          <p>Thanks for sharing the details.</p>
        </div>
      </ModalShell>
    );
  }

  const nextDisabled = (step === 1 && (!form.song_title || !form.artist_name || !form.ownership || !form.language || !form.rights_confirm))
    || (step === 2 && (!form.video_type || !form.real_look || !form.budget || !form.faces))
    || (step === 3 && (!form.name || !form.phone || !form.email || !form.consent || !form.privacy));

  const facesChoice = form.faces;

  return (
    <ModalShell
      title={cfg.cards?.ai_video?.title || "Need a Realistic AI Music Video?"}
      subtitle="Three quick steps."
      step={step} totalSteps={3} isDirty={dirty}
      onClose={onClose}
      onBack={back} onNext={next} onSubmit={submit}
      nextDisabled={nextDisabled} submitting={submitting}
      backDisabled={step === 1} submitLabel="Send My Brief"
      dataTestId="aivideo-modal"
    >
      <input type="text" tabIndex={-1} autoComplete="off" value={form.website} onChange={(e) => update({ website: e.target.value })} className="hlc-honeypot" aria-hidden="true" />

      {step === 1 && (
        <>
          <Field label="Song title" required error={errors.song_title}>
            <TextInput value={form.song_title} onChange={(v) => update({ song_title: v })} error={errors.song_title} maxLength={120} dataTestId="aiv-song-title" />
          </Field>
          <Field label="Artist name" required error={errors.artist_name}>
            <TextInput value={form.artist_name} onChange={(v) => update({ artist_name: v })} error={errors.artist_name} maxLength={120} dataTestId="aiv-artist-name" />
          </Field>
          <Field label="When are you releasing this song?" required error={errors.release_date}>
            <DateInput value={form.release_date} onChange={(v) => update({ release_date: v })} error={errors.release_date} disabled={form.release_tbd} dataTestId="aiv-release-date" />
            <label className="hlc-inline-check">
              <input type="checkbox" checked={form.release_tbd} onChange={(e) => update({ release_tbd: e.target.checked, release_date: e.target.checked ? "" : form.release_date })} data-testid="aiv-release-tbd" />
              <span>Release date not decided yet</span>
            </label>
          </Field>
          <Field label="Who owns this song?" required error={errors.ownership}>
            <ChoiceCards options={OWNERSHIP} value={form.ownership} onChange={(v) => update({ ownership: v })} dataTestId="aiv-ownership" />
          </Field>
          {(form.ownership === "My label owns it" || form.ownership === "Co-owned with another artist or producer") && (
            <Field label="Label or co-owner name" required error={errors.label_name}>
              <TextInput value={form.label_name} onChange={(v) => update({ label_name: v })} error={errors.label_name} dataTestId="aiv-label" />
            </Field>
          )}
          <Field label="Link to the song, or upload the audio" required={!form.audio_file && !form.song_link} error={errors.song_link} helper="Share a link OR upload mp3/wav (max 30MB)">
            <TextInput value={form.song_link} onChange={(v) => update({ song_link: v })} error={errors.song_link} placeholder="https://…" dataTestId="aiv-song-link" />
            <FileUpload
              files={form.audio_file ? [form.audio_file] : []}
              onChange={(arr) => update({ audio_file: arr[arr.length - 1] || null })}
              kind="audio"
              accept={["mp3", "wav"]}
              max={1}
              maxSize={30 * 1024 * 1024}
              helper={null}
              dataTestId="aiv-audio-upload"
            />
          </Field>
          <Field label="Language" required error={errors.language}>
            <Select value={form.language} onChange={(v) => update({ language: v })} options={LANGUAGES} dataTestId="aiv-language" />
          </Field>
          <div className="hlc-rights-box">
            <label className={`hlc-check ${errors.rights_confirm ? "has-error" : ""}`}>
              <input type="checkbox" checked={form.rights_confirm} onChange={(e) => update({ rights_confirm: e.target.checked })} data-testid="aiv-rights-confirm" />
              <span>I confirm I have the rights to this song and to everything I am sending with it, and that Cross Media Networks may use them to produce this video.</span>
            </label>
            <div className="hlc-rights-note">If a label or another person owns part of this song, get their written permission before you submit. We will ask for it before production starts.</div>
            {errors.rights_confirm ? <div className="hlc-error">{errors.rights_confirm}</div> : null}
          </div>
        </>
      )}

      {step === 2 && (
        <>
          <Field label="What do you want made?" required error={errors.video_type}>
            <ChoiceCards options={types} value={form.video_type} onChange={(v) => update({ video_type: v })} dataTestId="aiv-video-type" />
          </Field>
          <Field label="How real should it look?" required error={errors.real_look}>
            <Chips options={REAL_LOOK} value={form.real_look} onChange={(v) => update({ real_look: v })} dataTestId="aiv-real-look" />
          </Field>
          <Field label="Mood of the video" helper="Pick up to 3">
            <Chips options={MOODS} multi value={form.moods} onChange={(v) => update({ moods: v })} maxSelect={3} dataTestId="aiv-moods" />
          </Field>
          <Field label="Where should it be set?">
            <Chips options={SETTINGS} multi value={form.settings} onChange={(v) => update({ settings: v })} dataTestId="aiv-settings" />
          </Field>
          <Field label="Length">
            <Chips options={LENGTHS} value={form.length} onChange={(v) => update({ length: v })} dataTestId="aiv-length" />
          </Field>
          <Field label="Where will you post it">
            <Chips options={WHERE_POST} multi value={form.where_post} onChange={(v) => update({ where_post: v })} dataTestId="aiv-where-post" />
          </Field>
          <Field label="Lyrics on screen?">
            <Chips options={LYRICS} value={form.lyrics} onChange={(v) => update({ lyrics: v })} dataTestId="aiv-lyrics" />
          </Field>
          <Field label="Do you have a concept in mind?">
            <TextArea value={form.concept} onChange={(v) => update({ concept: v })} maxLength={400} dataTestId="aiv-concept" />
          </Field>
          <Field label="Reference links" helper="A video whose look you want (up to 3)">
            {[0, 1, 2].map(i => (
              <TextInput
                key={i}
                value={form.refs[i] || ""}
                onChange={(v) => { const r = [...(form.refs || ["", "", ""])]; r[i] = v; update({ refs: r }); }}
                placeholder={`Reference ${i + 1}`}
                dataTestId={`aiv-ref-${i}`}
              />
            ))}
          </Field>
          <Field label="When do you need it delivered" error={errors.deliver_by}>
            <DateInput value={form.deliver_by} onChange={(v) => update({ deliver_by: v })} error={errors.deliver_by} dataTestId="aiv-deliver-by" />
          </Field>
          <Field label="Budget range" required error={errors.budget}>
            <Select value={form.budget} onChange={(v) => update({ budget: v })} options={budgets} dataTestId="aiv-budget" />
          </Field>

          {/* Faces section */}
          <div className="hlc-rights-box">
            <div className="hlc-field-label">Should a real person appear in this video? <span className="hlc-req">*</span></div>
            <ChoiceCards options={FACES_CHOICES} value={form.faces} onChange={(v) => update({ faces: v, photo_files: v && v.startsWith("Yes") ? form.photo_files : [], face_consent_self: false, face_consent_others: false, who_else: "" })} dataTestId="aiv-faces" />
            {errors.faces ? <div className="hlc-error">{errors.faces}</div> : null}
            {(facesChoice === "Yes — me, the artist" || facesChoice === "Yes — me and other people") && (
              <>
                <div className="hlc-helper hlc-mt10">Clear, well-lit photos from different angles. The more you give us, the closer the result.</div>
                <FileUpload
                  files={form.photo_files}
                  onChange={(arr) => update({ photo_files: arr })}
                  kind="image"
                  accept={["jpg", "jpeg", "png", "webp", "heic", "heif"]}
                  min={3} max={10}
                  maxSize={10 * 1024 * 1024}
                  helper="We keep these files only while we are working on your video, and delete them when the project is closed."
                  dataTestId="aiv-photos"
                />
                {errors.photo_files ? <div className="hlc-error">{errors.photo_files}</div> : null}
              </>
            )}
            {facesChoice === "Yes — me, the artist" && (
              <>
                <label className={`hlc-check hlc-mt10 ${errors.face_consent_self ? "has-error" : ""}`}>
                  <input type="checkbox" checked={form.face_consent_self} onChange={(e) => update({ face_consent_self: e.target.checked })} data-testid="aiv-face-consent-self" />
                  <span>These photos are of me, and I agree that Cross Media Networks may use my face and likeness to generate this video.</span>
                </label>
                {errors.face_consent_self ? <div className="hlc-error">{errors.face_consent_self}</div> : null}
              </>
            )}
            {facesChoice === "Yes — me and other people" && (
              <>
                <Field label="Who else appears" required error={errors.who_else}>
                  <TextArea value={form.who_else} onChange={(v) => update({ who_else: v })} maxLength={300} dataTestId="aiv-who-else" placeholder="Name each person and their role" />
                </Field>
                <label className={`hlc-check hlc-mt10 ${errors.face_consent_others ? "has-error" : ""}`}>
                  <input type="checkbox" checked={form.face_consent_others} onChange={(e) => update({ face_consent_others: e.target.checked })} data-testid="aiv-face-consent-others" />
                  <span>I have written permission from every person who appears in this video for their face and likeness to be recreated. I will send that permission before production starts.</span>
                </label>
                {errors.face_consent_others ? <div className="hlc-error">{errors.face_consent_others}</div> : null}
                <div className="hlc-rights-note">We cannot generate a real person's face without their written consent, even if you have their photos. This includes actors, friends, family and other artists.</div>
              </>
            )}
          </div>
        </>
      )}

      {step === 3 && (
        <>
          <Field label="Full name" required error={errors.name}>
            <TextInput value={form.name} onChange={(v) => update({ name: v })} error={errors.name} dataTestId="aiv-name" />
          </Field>
          <Field label="Phone / WhatsApp" required error={errors.phone}>
            <PhoneInput value={form.phone} onChange={(v) => update({ phone: v })} country={form.phone_country} onCountryChange={(v) => update({ phone_country: v })} error={errors.phone} />
          </Field>
          <Field label="Email" required error={errors.email}>
            <TextInput type="email" value={form.email} onChange={(v) => update({ email: v })} error={errors.email} dataTestId="aiv-email" />
          </Field>
          <Field label="Instagram handle">
            <TextInput value={form.instagram} onChange={(v) => update({ instagram: v })} placeholder="@yourhandle" dataTestId="aiv-insta" />
          </Field>
          <Field label="Anything else">
            <TextArea value={form.message} onChange={(v) => update({ message: v })} maxLength={300} dataTestId="aiv-message" />
          </Field>
          <label className={`hlc-consent ${errors.consent ? "has-error" : ""}`}>
            <input type="checkbox" checked={form.consent} onChange={(e) => update({ consent: e.target.checked })} data-testid="aiv-consent" />
            <span>I agree that Cross Media Networks can contact me on this phone number and email about this enquiry.</span>
          </label>
          {errors.consent ? <div className="hlc-error">{errors.consent}</div> : null}
          <label className={`hlc-consent ${errors.privacy ? "has-error" : ""}`}>
            <input type="checkbox" checked={form.privacy} onChange={(e) => update({ privacy: e.target.checked })} data-testid="aiv-privacy" />
            <span>I agree to the <a href="/privacy" target="_blank" rel="noopener noreferrer" style={{ textDecoration: "underline" }} data-testid="aiv-privacy-link">Privacy Policy</a></span>
          </label>
          {errors.privacy ? <div className="hlc-error">{errors.privacy}</div> : null}
        </>
      )}
    </ModalShell>
  );
}
