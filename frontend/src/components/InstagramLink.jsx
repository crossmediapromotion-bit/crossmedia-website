const IG = "M12 2.2c3.2 0 3.6 0 4.8.1 3.2.1 4.8 1.7 4.9 4.9.1 1.3.1 1.6.1 4.8s0 3.6-.1 4.8c-.1 3.2-1.7 4.8-4.9 4.9-1.3.1-1.6.1-4.8.1s-3.6 0-4.8-.1c-3.3-.1-4.8-1.7-4.9-4.9C2.2 15.6 2.2 15.2 2.2 12s0-3.6.1-4.8C2.4 3.9 3.9 2.4 7.2 2.3 8.4 2.2 8.8 2.2 12 2.2zm0 3.1a6.7 6.7 0 100 13.4 6.7 6.7 0 000-13.4zm0 11.1a4.4 4.4 0 110-8.8 4.4 4.4 0 010 8.8zm6.9-12.9a1.6 1.6 0 100 3.2 1.6 1.6 0 000-3.2z";

export const cleanHandle = (h) => String(h || "").trim().replace(/^https?:\/\/(www\.)?instagram\.com\//i, "").replace(/[/?#].*$/, "").replace(/^@/, "");

// The Instagram logo in its real colours; opens the profile in a new tab.
export function InstagramLink({ handle, size = 20, showHandle = false, testid }) {
  const h = cleanHandle(handle);
  if (!h) return null;
  return (
    <a href={`https://instagram.com/${h}`} target="_blank" rel="noreferrer" onClick={e => e.stopPropagation()} data-row-stop
      className="inline-flex items-center gap-1.5 font-semibold text-slate-800 hover:text-pink-600" aria-label={`Open @${h} on Instagram`} data-testid={testid || "instagram-link"}>
      <span className="inline-flex items-center justify-center rounded-[28%] shrink-0" style={{ width: size, height: size, background: "radial-gradient(circle at 30% 107%, #fdf497 0%, #fdf497 5%, #fd5949 45%, #d6249f 60%, #285AEB 90%)" }}>
        <svg viewBox="0 0 24 24" width={size * 0.66} height={size * 0.66} fill="#fff" aria-hidden="true"><path d={IG} /></svg>
      </span>
      {showHandle && <span>@{h}</span>}
    </a>
  );
}
