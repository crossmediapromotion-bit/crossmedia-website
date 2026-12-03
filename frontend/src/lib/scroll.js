// Smooth-scroll a section into view only when it is not already fully visible.
export function revealSection(el) {
  if (!el) return;
  const r = el.getBoundingClientRect();
  const bottomClear = window.innerWidth < 768 ? 170 : 24;
  if (r.top >= 16 && r.bottom <= window.innerHeight - bottomClear) return;
  el.scrollIntoView({ behavior: "smooth", block: "start" });
}
