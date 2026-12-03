import { useEffect, useState } from "react";
import { Play } from "lucide-react";
import api from "@/lib/api";
import PromotionEnquiryModal from "@/components/PromotionEnquiryModal";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const metaLine = (p, withMonth = false) => {
  const date = [withMonth && p.month ? MONTHS[p.month - 1] : null, p.year].filter(Boolean).join(" ");
  return [p.client, date].filter(Boolean).join(" · ");
};

export const Thumb = ({ p, large, featured, className = "" }) => (
  <div className={`pf-thumb ${className}`}>
    {p.thumbnail ? <img src={p.thumbnail} alt={p.title} loading="lazy" decoding="async" /> : null}
    {p.label ? <span className="pf-label">{p.label}</span> : null}
    {featured ? <span className="pf-featured-badge">FEATURED</span> : null}
    <span className={`pf-play ${large ? "pf-play-lg" : ""}`}><Play className={large ? "w-8 h-8 fill-current ml-1" : "w-5 h-5 fill-current ml-0.5"} /></span>
  </div>
);

export function setPageMeta({ title, description, image }) {
  document.title = title;
  const abs = image && image.startsWith("/") ? window.location.origin + image : image;
  const set = (attr, key, val) => {
    if (!val) return;
    let el = document.head.querySelector(`meta[${attr}="${key}"]`);
    if (!el) { el = document.createElement("meta"); el.setAttribute(attr, key); document.head.appendChild(el); }
    el.setAttribute("content", val);
  };
  set("name", "description", description);
  set("property", "og:title", title);
  set("property", "og:description", description);
  set("property", "og:image", abs);
  set("property", "og:url", window.location.href);
}

export function usePromotionModal() {
  const [cfg, setCfg] = useState(null);
  const [open, setOpen] = useState(false);
  useEffect(() => { api.get("/public/home-lead-config").then(r => setCfg(r.data)).catch(() => {}); }, []);
  const modal = open && cfg ? <PromotionEnquiryModal cfg={cfg} onClose={() => setOpen(false)} /> : null;
  return [() => setOpen(true), modal];
}
