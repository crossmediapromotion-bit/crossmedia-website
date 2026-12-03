import PublicHeader from "@/components/layout/PublicHeader";
import { useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import api from "@/lib/api";
import { toast } from "sonner";

export default function RequestCall() {
  const { service } = useParams();
  const nav = useNavigate();
  const [f, setF] = useState({ name: "", email: "", phone: "", whatsapp: "", message: "" });
  const submit = async (e) => {
    e.preventDefault();
    try {
      await api.post("/request-call", { service_id: service, service_name: service.replace(/_/g, " "), ...f });
      toast.success("Request received! Our team will call you soon.");
      nav("/");
    } catch { toast.error("Failed. Please retry."); }
  };
  return (
    <div className="bg-white min-h-screen">
      <PublicHeader />
      <section className="max-w-lg mx-auto px-6 py-14">
        <div className="badge-accent mb-3">Request a Call</div>
        <h1 className="text-4xl font-heading font-extrabold text-slate-900 mb-2 capitalize">{service.replace(/_/g, " ")}</h1>
        <p className="text-slate-500 mb-6">Share your details and our team will call you within 24 hours.</p>
        <form onSubmit={submit} className="card p-6 space-y-3" data-testid="request-call-form">
          <input required placeholder="Your Name" className="input-field" value={f.name} onChange={e => setF({...f, name: e.target.value})} />
          <input required type="email" placeholder="Email" className="input-field" value={f.email} onChange={e => setF({...f, email: e.target.value})} />
          <input required placeholder="Phone" className="input-field" value={f.phone} onChange={e => setF({...f, phone: e.target.value})} />
          <input placeholder="WhatsApp" className="input-field" value={f.whatsapp} onChange={e => setF({...f, whatsapp: e.target.value})} />
          <textarea placeholder="Project details" rows={4} className="input-field" value={f.message} onChange={e => setF({...f, message: e.target.value})} />
          <button type="submit" className="btn-primary w-full justify-center" data-testid="request-call-submit">Request Call</button>
        </form>
      </section>
    </div>
  );
}
