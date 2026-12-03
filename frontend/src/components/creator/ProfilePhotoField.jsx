import { useRef, useState } from "react";
import Cropper from "react-easy-crop";
import { toast } from "sonner";
import { Camera, ImagePlus, UserRound } from "lucide-react";
import api, { API, formatErr } from "@/lib/api";
import { CreatorAvatar } from "@/components/creator/CreatorAvatar";

const EXTS = ["jpg", "jpeg", "png", "webp", "heic", "heif"];
const BTN = "inline-flex items-center gap-2 px-4 py-2 rounded-full text-white text-sm font-bold bg-gradient-to-r from-pink-600 to-orange-500 hover:opacity-90 transition-opacity disabled:opacity-50";
const isTouch = () => typeof window !== "undefined" && window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
export const photoUrl = (u) => (u && u.startsWith("/api/") ? `${API.replace(/\/api$/, "")}${u}` : u);

async function cropToBlob(src, px) {
  const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = src; });
  const c = document.createElement("canvas");
  c.width = 800; c.height = 800;
  c.getContext("2d").drawImage(img, px.x, px.y, px.width, px.height, 0, 0, 800, 800);
  return new Promise(res => c.toBlob(res, "image/jpeg", 0.92));
}

function DirectoryPreview({ src, area, name, handle }) {
  const style = src && area ? { backgroundImage: `url(${src})`, backgroundSize: `${10000 / area.width}%`, backgroundPosition: `${area.width >= 100 ? 0 : (area.x / (100 - area.width)) * 100}% ${area.height >= 100 ? 0 : (area.y / (100 - area.height)) * 100}%` } : {};
  return (
    <div className="rounded-2xl border border-[#EDEDF0] bg-white p-4 w-44 text-center" data-testid="photo-directory-preview">
      <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-2">How artists see you</div>
      {src ? <div className="w-20 h-20 rounded-full mx-auto bg-slate-100 bg-no-repeat" style={style} /> : <CreatorAvatar name={name} size={80} className="mx-auto" />}
      <div className="mt-2 font-semibold text-sm text-slate-900 truncate">{name || "Your name"}</div>
      <div className="text-xs text-slate-500 truncate">{handle || "@handle"}</div>
    </div>
  );
}

export function ProfilePhotoField({ value, onChange, uploadPath = "/uploads/profile-photo", name, handle, error, testid = "profile-photo" }) {
  const [src, setSrc] = useState(null);
  const [crop, setCrop] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [area, setArea] = useState(null);
  const [px, setPx] = useState(null);
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);
  const gallery = useRef(null), camera = useRef(null);

  const pick = async (file) => {
    if (!file) return;
    const ext = (file.name.split(".").pop() || "").toLowerCase();
    if (!EXTS.includes(ext)) return toast.error("Use a JPG, PNG, HEIC or WEBP photo.");
    if (file.size > 5 * 1024 * 1024) return toast.error("That photo is over 5 MB. Try a smaller one.");
    setBusy(true);
    try {
      if (["heic", "heif"].includes(ext)) {
        const fd = new FormData(); fd.append("file", file);
        const { data } = await api.post("/uploads/photo-preview", fd);
        setSrc(data.data_url);
      } else {
        setSrc(await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(file); }));
      }
      setZoom(1); setCrop({ x: 0, y: 0 });
    } catch (e) { toast.error(e.response ? formatErr(e.response.data?.detail) : "Upload failed. Check your connection and try again."); }
    finally { setBusy(false); }
  };
  const save = async () => {
    setBusy(true);
    try {
      const blob = await cropToBlob(src, px);
      const fd = new FormData(); fd.append("file", blob, "photo.jpg");
      const { data } = await api.post(uploadPath, fd);
      onChange(data.url); setSrc(null); toast.success("Photo saved");
    } catch (e) { toast.error(e.response?.status === 400 ? formatErr(e.response.data?.detail) : "Upload failed. Check your connection and try again."); }
    finally { setBusy(false); }
  };
  const retake = () => { setSrc(null); setTimeout(() => (isTouch() ? camera : gallery).current?.click(), 0); };

  return (
    <div data-testid={testid}>
      <div className="text-xs font-bold text-slate-600 mb-1">Profile photo<span className="text-pink-600"> *</span></div>
      <p className="text-xs text-slate-500 mb-2">A clear photo of your face. Artists see this when they pick creators for a campaign.</p>
      <input ref={gallery} type="file" accept=".jpg,.jpeg,.png,.webp,.heic,.heif,image/*" className="hidden" onChange={e => { pick(e.target.files?.[0]); e.target.value = ""; }} data-testid={`${testid}-gallery-input`} />
      <input ref={camera} type="file" accept="image/*" capture="user" className="hidden" onChange={e => { pick(e.target.files?.[0]); e.target.value = ""; }} data-testid={`${testid}-camera-input`} />
      {src ? (
        <div className="flex flex-col sm:flex-row gap-4 items-start" data-testid={`${testid}-cropper`}>
          <div className="w-full sm:w-72">
            <div className="relative w-full aspect-square rounded-2xl overflow-hidden bg-slate-100">
              <Cropper image={src} crop={crop} zoom={zoom} aspect={1} cropShape="round" showGrid={false} onCropChange={setCrop} onZoomChange={setZoom} onCropComplete={(a, p) => { setArea(a); setPx(p); }} />
            </div>
            <input type="range" min={1} max={3} step={0.01} value={zoom} onChange={e => setZoom(Number(e.target.value))} className="w-full mt-2 accent-pink-600" aria-label="Zoom" data-testid={`${testid}-zoom`} />
            <div className="flex gap-2 mt-2">
              <button type="button" onClick={save} disabled={busy || !px} className={BTN} data-testid={`${testid}-save`}>{busy ? "Saving…" : "Save"}</button>
              <button type="button" onClick={retake} className="px-4 py-2 rounded-full border border-[#EDEDF0] text-sm font-semibold text-slate-700" data-testid={`${testid}-retake`}>Retake</button>
            </div>
          </div>
          <DirectoryPreview src={src} area={area} name={name} handle={handle} />
        </div>
      ) : (
        <div onDragOver={e => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={e => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files?.[0]); }}
          className={`rounded-2xl border-2 border-dashed ${drag ? "border-pink-400 bg-pink-50" : "border-[#EDEDF0] bg-white"} p-5 flex flex-col sm:flex-row items-center gap-4 transition-colors`} data-testid={`${testid}-dropzone`}>
          {value || (name || "").trim() ? <CreatorAvatar name={name} src={value} size={80} testid={`${testid}-current`} />
            : <div className="w-20 h-20 rounded-full bg-slate-100 text-slate-400 flex items-center justify-center shrink-0" data-testid={`${testid}-placeholder`}><UserRound className="w-9 h-9" /></div>}
          <div className="flex flex-wrap gap-2 justify-center sm:justify-start">
            {isTouch() && <button type="button" disabled={busy} onClick={() => camera.current?.click()} className={BTN} data-testid={`${testid}-take`}><Camera className="w-4 h-4" />Take a photo</button>}
            <button type="button" disabled={busy} onClick={() => gallery.current?.click()} className={BTN} data-testid={`${testid}-choose`}><ImagePlus className="w-4 h-4" />{busy ? "Loading…" : value ? "Change photo" : "Choose from gallery"}</button>
            {!isTouch() && <span className="self-center text-xs text-slate-400">or drag a photo here</span>}
          </div>
        </div>
      )}
      <p className="text-xs text-slate-500 mt-2">Face clearly visible, good light, no group photos.</p>
      <p className="text-xs text-slate-500">This photo is public to artists and businesses browsing the network.</p>
      {error && <p className="mt-1 text-xs text-red-600" data-testid={`${testid}-error`}>{error}</p>}
    </div>
  );
}
