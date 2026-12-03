import { useEffect, useState } from "react";
import { MessageCircle } from "lucide-react";
import api from "@/lib/api";
import { getUTM, getReferrer, getPageUrl } from "@/lib/tracking";

const KEY = "cm_wa_pulsed";

export default function WhatsAppFAB({ pageKey = "default", serviceName, className = "" }) {
  const [settings, setSettings] = useState(null);
  const [showTooltip, setShowTooltip] = useState(false);
  const [pulsed, setPulsed] = useState(false);

  useEffect(() => {
    api.get("/public/site-settings").then(r => setSettings(r.data)).catch(() => {});
    if (!sessionStorage.getItem(KEY)) {
      const t = setTimeout(() => { setShowTooltip(true); }, 800);
      const t2 = setTimeout(() => { setShowTooltip(false); sessionStorage.setItem(KEY, "1"); setPulsed(true); }, 4200);
      return () => { clearTimeout(t); clearTimeout(t2); };
    } else { setPulsed(true); }
  }, []);

  const inHours = settings?.hours?.in_hours;
  const number = settings?.whatsapp?.number;
  const prefills = settings?.prefills || {};
  const rawMsg = prefills[pageKey] || prefills.default || "Hi Cross Media, I'd like to know more about your services.";
  const message = serviceName ? rawMsg.replace("{service}", serviceName) : rawMsg;
  const href = number ? `https://wa.me/${number}?text=${encodeURIComponent(message)}` : "#";

  const onClick = async () => {
    try {
      const r = await api.post("/public/whatsapp-clicks", {
        page: window.location.href, page_key: pageKey, service_name: serviceName || "",
        utm: getUTM(), referrer: getReferrer(),
      });
      // if backend returned a different number (round-robin), use it
      if (r.data?.number) {
        const url = `https://wa.me/${r.data.number}?text=${encodeURIComponent(message)}`;
        window.open(url, "_blank");
        return false;
      }
    } catch {}
  };

  if (!number) return null;

  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      onClick={onClick}
      className={`fixed z-50 bottom-24 md:bottom-6 right-4 md:right-6 group ${className}`}
      data-testid="whatsapp-fab"
      aria-label="Chat with us on WhatsApp"
    >
      <div className="relative">
        {!pulsed && <span className="absolute inset-0 rounded-full bg-[#25D366] opacity-70 animate-ping"></span>}
        <div className="relative w-14 h-14 rounded-full bg-[#25D366] hover:bg-[#1eb057] text-white flex items-center justify-center shadow-2xl transition">
          <MessageCircle className="w-7 h-7" />
          {inHours && <span className="absolute top-0 right-0 w-3 h-3 rounded-full bg-green-400 border-2 border-white" title="Online"></span>}
        </div>
        {showTooltip && (
          <div className="hidden md:block absolute right-16 top-1/2 -translate-y-1/2 whitespace-nowrap bg-white border border-[#EDEDF0] text-[#111827] text-xs font-semibold px-3 py-2 rounded-lg shadow-lg">
            Chat with us on WhatsApp
            <span className="absolute right-[-6px] top-1/2 -translate-y-1/2 w-0 h-0 border-t-4 border-b-4 border-l-4 border-t-transparent border-b-transparent border-l-slate-900"></span>
          </div>
        )}
      </div>
    </a>
  );
}
