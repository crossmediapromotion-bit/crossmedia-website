import { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";

export default function StickyMobileCTA({ onClick, label = "Get a Custom Plan", entryPoint = "Sticky CTA" }) {
  const [show, setShow] = useState(false);

  useEffect(() => {
    const onScroll = () => setShow(window.scrollY > 500);
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  if (!show) return null;
  return (
    <div className="md:hidden fixed bottom-0 left-0 right-0 z-40 bg-white/95 backdrop-blur border-t border-slate-200 px-4 py-3 shadow-2xl" data-testid="sticky-mobile-cta">
      <button
        onClick={() => onClick?.(entryPoint)}
        className="w-full inline-flex items-center justify-center gap-2 rounded-full cm-gradient text-white font-bold py-3 shadow-lg"
        data-testid="sticky-mobile-cta-btn"
      >
        {label} <ArrowRight className="w-4 h-4" />
      </button>
    </div>
  );
}
