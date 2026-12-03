import { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import { Quote, ChevronLeft, ChevronRight } from "lucide-react";

export default function TestimonialsRotator() {
  const [items, setItems] = useState([]);
  const [idx, setIdx] = useState(0);
  const [paused, setPaused] = useState(false);

  useEffect(() => { api.get("/testimonials").then(r => setItems(r.data)); }, []);
  useEffect(() => {
    if (paused || items.length < 2) return;
    const t = setInterval(() => setIdx(i => (i + 1) % items.length), 5000);
    return () => clearInterval(t);
  }, [paused, items.length]);

  if (items.length === 0) return null;
  const current = items[idx];

  return (
    <section
      className="max-w-5xl mx-auto px-6 py-14"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      data-testid="testimonials-rotator"
    >
      <div className="relative card p-8 md:p-10 overflow-hidden">
        {/* Subtle gradient accent behind quote icon */}
        <Quote className="absolute -top-2 -left-2 w-24 h-24 text-pink-500/10" />
        <div className="relative">
          <div className="text-xs font-bold uppercase tracking-widest cm-gradient-text mb-4">What artists say</div>
          <blockquote
            key={current.id}
            className="text-xl md:text-2xl font-heading font-bold text-slate-900 leading-snug mb-6"
            style={{ animation: "fadeInSlide 0.5s ease-out" }}
            data-testid={`testimonial-quote-${current.id}`}
          >
            "{current.quote}"
          </blockquote>
          <div className="flex items-center justify-between flex-wrap gap-4">
            <div className="flex items-center gap-3">
              {current.author_image && (
                <img src={current.author_image} alt={current.author_name} className="w-11 h-11 rounded-full object-cover" />
              )}
              <div>
                <div className="font-heading font-bold text-slate-900">{current.author_name}</div>
                <div className="text-xs text-slate-500">{current.author_role}</div>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <button
                onClick={() => setIdx(i => (i - 1 + items.length) % items.length)}
                className="w-9 h-9 rounded-full border border-slate-200 hover:border-pink-300 hover:text-pink-600 flex items-center justify-center transition"
                aria-label="Previous"
                data-testid="testimonial-prev"
              ><ChevronLeft className="w-4 h-4" /></button>
              <div className="flex items-center gap-1.5">
                {items.map((_, i) => (
                  <button
                    key={i}
                    onClick={() => setIdx(i)}
                    className={`h-1.5 rounded-full transition-all ${i === idx ? "cm-gradient w-6" : "bg-slate-200 w-1.5 hover:bg-slate-300"}`}
                    aria-label={`Go to slide ${i + 1}`}
                    data-testid={`testimonial-dot-${i}`}
                  />
                ))}
              </div>
              <button
                onClick={() => setIdx(i => (i + 1) % items.length)}
                className="w-9 h-9 rounded-full border border-slate-200 hover:border-pink-300 hover:text-pink-600 flex items-center justify-center transition"
                aria-label="Next"
                data-testid="testimonial-next"
              ><ChevronRight className="w-4 h-4" /></button>
            </div>
          </div>
        </div>
      </div>
      <style>{`@keyframes fadeInSlide {from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:translateY(0)}}`}</style>
    </section>
  );
}
