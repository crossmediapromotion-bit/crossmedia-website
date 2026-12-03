import { useRef, useState } from "react";
import { toast } from "sonner";
import { Loader2, Camera } from "lucide-react";
import api, { formatErr } from "@/lib/api";
import { CreatorAvatar, isOwnPhoto, ownPhotoUrl } from "@/components/creator/CreatorAvatar";

// Gallery of uploaded photos only; no pasted links.
export function PhotoListField({ label = "Photos", value = [], onChange, uploadPath, max = 8, testid = "photo-list" }) {
  const photos = (value || []).filter(isOwnPhoto);
  return (
    <div className="md:col-span-2" data-testid={testid}>
      <span className="text-[10px] font-bold text-slate-500 uppercase">{label}</span>
      <div className="flex flex-wrap items-center gap-2 mt-1">
        {photos.map((p, i) => (
          <div key={p} className="relative">
            <img src={ownPhotoUrl(p)} alt="" className="w-14 h-14 rounded-lg object-cover" />
            <button type="button" onClick={() => onChange(photos.filter((_, j) => j !== i))} className="absolute -top-1.5 -right-1.5 w-5 h-5 rounded-full bg-white border border-[#EDEDF0] text-xs" data-testid={`${testid}-remove-${i}`}>×</button>
          </div>
        ))}
        {photos.length < max && <PhotoUploadButton name="+" uploadPath={uploadPath} size={56} onUploaded={url => onChange([...photos, url])} testid={`${testid}-add`} />}
      </div>
    </div>
  );
}

const EXTS = ["jpg", "jpeg", "png", "webp", "heic", "heif"];

export function PhotoUploadButton({ name, src, uploadPath, onUploaded, size = 32, testid }) {
  const ref = useRef(null);
  const [busy, setBusy] = useState(false);
  const up = async (file) => {
    if (!file) return;
    if (!EXTS.includes((file.name.split(".").pop() || "").toLowerCase())) return toast.error("Use a JPG, PNG, HEIC or WEBP photo.");
    if (file.size > 5 * 1024 * 1024) return toast.error("That photo is over 5 MB. Try a smaller one.");
    setBusy(true);
    try {
      const fd = new FormData(); fd.append("file", file);
      const { data } = await api.post(uploadPath, fd);
      toast.success("Photo saved"); onUploaded?.(data.url);
    } catch (e) { toast.error(e.response ? formatErr(e.response.data?.detail) : "Upload failed. Check your connection and try again."); }
    finally { setBusy(false); }
  };
  return (
    <>
      <button type="button" onClick={() => ref.current?.click()} disabled={busy} title="Upload photo" className="relative group shrink-0" data-testid={testid}>
        <CreatorAvatar name={name} src={src} size={size} />
        <span className="absolute inset-0 rounded-full bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center text-white">
          {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Camera className="w-3.5 h-3.5" />}
        </span>
      </button>
      <input ref={ref} type="file" accept=".jpg,.jpeg,.png,.webp,.heic,.heif" className="hidden" onChange={e => { up(e.target.files?.[0]); e.target.value = ""; }} data-testid={testid ? `${testid}-input` : undefined} />
    </>
  );
}
