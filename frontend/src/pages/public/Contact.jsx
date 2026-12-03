import PublicHeader from "@/components/layout/PublicHeader";
import { Mail, Phone, MessageCircle, MapPin, ExternalLink, Send } from "lucide-react";
import { useEffect, useState } from "react";
import { usePageTitle } from "@/lib/pageTitle";
import { PrivacyConsent } from "@/components/legal/Consents";
import api from "@/lib/api";
import { toast } from "sonner";
import PhoneField from "@/components/PhoneField";
import { validateWithDial } from "@/components/phone/PhoneInput";
import { execRecaptcha } from "@/lib/recaptcha";
import { getUTM, getReferrer, getPageUrl } from "@/lib/tracking";

export default function Contact() {
  usePageTitle("contact");
  const [form, setForm] = useState({ name: "", email: "", phone: "", phone_code: "+91", message: "", website: "" });
  const [settings, setSettings] = useState(null);
  const [busy, setBusy] = useState(false);
  const [privacy, setPrivacy] = useState(false);
  useEffect(() => { api.get("/public/site-settings").then(r => setSettings(r.data)); }, []);

  const submit = async (e) => {
    e.preventDefault();
    if (!privacy) return toast.error("Please agree to the Privacy Policy");
    const pv = form.phone ? validateWithDial(form.phone, form.phone_code) : { ok: true };
    if (!pv.ok) return toast.error(pv.error);
    setBusy(true);
    try {
      const token = await execRecaptcha("contact");
      await api.post("/public/enquiries", {
        name: form.name, email: form.email, phone_code: form.phone_code, phone: form.phone,
        i_am_a: "Other", services_wanted: ["Not sure yet"], message: form.message,
        entry_point: "Contact Page", page_url: getPageUrl(), referrer: getReferrer(), utm: getUTM(),
        website: form.website, recaptcha_token: token, privacy_accepted: privacy,
      });
      toast.success(settings?.enquiry?.response_time_text || "Thanks! Our team will reach out soon.");
      setForm({ name: "", email: "", phone: "", phone_code: "+91", message: "", website: "" });
      setPrivacy(false);
    } catch (err) { toast.error("Failed. Please retry."); }
    finally { setBusy(false); }
  };

  const wa = settings?.whatsapp?.number || "919988744577";
  const waPrefill = settings?.prefills?.default || "Hi Cross Media, I'd like to know more.";
  const address = settings?.company?.entity_address || "";
  const mapsUrl = "https://maps.app.goo.gl/ggbd8YixGwsibXUTA";
  const embedSrc = `https://www.google.com/maps?q=${encodeURIComponent(address)}&output=embed`;

  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <section className="max-w-6xl mx-auto px-6 py-14 grid md:grid-cols-2 gap-10">
        <div>
          <div className="badge-accent mb-3">Contact Us</div>
          <h1 className="text-5xl font-heading font-extrabold text-slate-900 mb-4">Let's build something big.</h1>
          <p className="text-slate-600 mb-8">Artists, labels, brands — we'd love to hear from you.</p>
          <div className="space-y-3">
            <div className="flex items-center gap-3" data-testid="contact-email-row">
              <Mail className="w-4 h-4 text-pink-600 shrink-0" />
              <a href="mailto:info@crossmedianetworks.com" className="text-slate-700 hover:text-pink-600 transition" data-testid="contact-email">info@crossmedianetworks.com</a>
            </div>
            <div className="flex items-center gap-3" data-testid="contact-phone-row">
              <Phone className="w-4 h-4 text-pink-600 shrink-0" />
              <a href={`tel:${settings?.whatsapp?.display_primary || "+919988744577"}`} className="text-slate-700 hover:text-pink-600 transition">{settings?.whatsapp?.display_primary || "+91 99887-44577"}</a>
            </div>
            <div className="flex items-start gap-3" data-testid="contact-whatsapp-row">
              <MessageCircle className="w-4 h-4 text-pink-600 shrink-0 mt-1" />
              <div className="text-slate-700 leading-relaxed w-full">
                <div>WhatsApp:</div>
                <a href={`https://wa.me/${wa}?text=${encodeURIComponent(waPrefill)}`} target="_blank" rel="noreferrer" className="block hover:text-pink-600 transition">{settings?.whatsapp?.display_primary || "+91 99887-44577"}</a>
                {settings?.whatsapp?.display_secondary && <a href={`https://wa.me/${(settings.whatsapp.display_secondary || "").replace(/\D/g,"")}`} target="_blank" rel="noreferrer" className="block hover:text-pink-600 transition">{settings.whatsapp.display_secondary}</a>}
                <a href={`https://wa.me/${wa}?text=${encodeURIComponent(waPrefill)}`} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-2 px-4 py-2 rounded-full bg-[#25D366] text-white font-bold text-xs hover:bg-[#1eb057] transition" data-testid="contact-wa-btn"><MessageCircle className="w-3.5 h-3.5" /> WhatsApp Us</a>
              </div>
            </div>
            <div className="flex items-start gap-3" data-testid="contact-address-row">
              <MapPin className="w-4 h-4 text-pink-600 shrink-0 mt-1" />
              <span className="text-slate-700 leading-relaxed">{address}</span>
            </div>
          </div>

          <div className="mt-6 rounded-xl overflow-hidden border border-slate-200 shadow-sm" data-testid="contact-map">
            <iframe title="Cross Media Location" src={embedSrc} width="100%" height="300" style={{ border: 0 }} loading="lazy" referrerPolicy="no-referrer-when-downgrade" allowFullScreen />
          </div>
          <a href={mapsUrl} target="_blank" rel="noreferrer" className="mt-3 inline-flex items-center gap-2 text-sm font-medium text-pink-600 hover:text-pink-700 transition" data-testid="contact-map-link">View on Google Maps <ExternalLink className="w-4 h-4" /></a>
        </div>
        <form onSubmit={submit} className="card p-6 space-y-3 self-start" data-testid="contact-form">
          <input aria-hidden tabIndex={-1} autoComplete="off" className="hidden" value={form.website} onChange={e => setForm({ ...form, website: e.target.value })} />
          <input required placeholder="Your Name" className="input-field" value={form.name} onChange={e => setForm({...form, name: e.target.value})} data-testid="contact-name" />
          <input required type="email" placeholder="Email" className="input-field" value={form.email} onChange={e => setForm({...form, email: e.target.value})} data-testid="contact-email" />
          <PhoneField value={form.phone} onChange={v => setForm({ ...form, phone: v })} code={form.phone_code} onCodeChange={c => setForm({ ...form, phone_code: c })} testid="contact-phone" />
          <textarea placeholder="Tell us about your project" rows={4} className="input-field" value={form.message} onChange={e => setForm({...form, message: e.target.value})} data-testid="contact-message" />
          <PrivacyConsent checked={privacy} onChange={setPrivacy} testid="contact-privacy" />
          <button type="submit" disabled={busy || !privacy} className="btn-primary w-full justify-center disabled:opacity-50" data-testid="contact-submit"><Send className="w-4 h-4" /> {busy ? "Sending…" : "Send Message"}</button>
        </form>
      </section>
    </div>
  );
}
