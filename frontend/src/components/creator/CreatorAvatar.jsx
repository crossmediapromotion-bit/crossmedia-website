import { useEffect, useState } from "react";
import { API } from "@/lib/api";

// Only files in our own storage are shown; anything else (external, scraped, generated, stock) falls back to initials.
export const isOwnPhoto = (u) => typeof u === "string" && (u.startsWith("/api/") || u.startsWith("data:") || u.startsWith("blob:"));
export const ownPhotoUrl = (u) => (u.startsWith("/api/") ? `${API.replace(/\/api$/, "")}${u}` : u);
const usable = isOwnPhoto;
const full = ownPhotoUrl;

export const creatorInitials = (name) => {
  const w = String(name || "").replace(/^@+/, "").trim().split(/\s+/).filter(Boolean);
  if (!w.length) return "?";
  return ((w[0][0] || "") + (w.length > 1 ? w[w.length - 1][0] : "")).toUpperCase();
};

export function CreatorAvatar({ name, src, size = 40, className = "", testid }) {
  const [bad, setBad] = useState(false);
  useEffect(() => { setBad(false); }, [src]);
  const box = { width: size, height: size };
  if (usable(src) && !bad) {
    return <img src={full(src)} alt={name || ""} onError={() => setBad(true)} style={box} className={`rounded-full object-cover shrink-0 ${className}`} data-testid={testid} />;
  }
  return (
    <div style={{ ...box, fontSize: Math.max(10, Math.round(size * 0.38)) }} aria-label={name || ""}
      className={`rounded-full shrink-0 flex items-center justify-center font-bold text-white bg-gradient-to-br from-pink-600 to-orange-500 select-none ${className}`} data-testid={testid}>
      {creatorInitials(name)}
    </div>
  );
}

// Wide photo slot (talent cards): uploaded photo, otherwise the same initials circle on a soft brand tint.
export function PhotoCover({ name, src, className = "", size = 88, testid }) {
  const [bad, setBad] = useState(false);
  useEffect(() => { setBad(false); }, [src]);
  if (usable(src) && !bad) return <img src={full(src)} alt={name || ""} onError={() => setBad(true)} className={`object-cover ${className}`} data-testid={testid} />;
  return (
    <div className={`flex items-center justify-center bg-gradient-to-br from-[#FDEBF1] to-[#FFF1E8] ${className}`} data-testid={testid}>
      <CreatorAvatar name={name} size={size} />
    </div>
  );
}
