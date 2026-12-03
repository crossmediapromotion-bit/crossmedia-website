import { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import { useNavigate, Link } from "react-router-dom";
import { toast } from "sonner";
import { formatErr } from "@/lib/api";
import { X, Zap, Upload, Music, Loader2, CheckCircle2, Trash2 } from "lucide-react";
import SongPartPicker, { isSongPartValid, parseTs } from "@/components/SongPartPicker";
import { useCart, useCartSynced, useCartInfluencers, usePagePackages, readCart, EMPTY_CART, useMinInfluencers, influencerBlocked, influencerNeedText, cartLines, channelPicks, toggleChannel } from "@/lib/cart";
import { BackLink } from "@/components/nav/BackLink";
import { allowLeave } from "@/components/nav/LeaveGuard";
import { Plus } from "lucide-react";
import { MinInfluencerHint } from "@/components/CartButton";
import { NdaBox } from "@/components/legal/Consents";
import { CreatorAvatar } from "@/components/creator/CreatorAvatar";
import { WalletSplit } from "@/components/credits/WalletSplit";
import { UnavailableInCart } from "@/components/credits/UnavailableInCart";
import { ChannelMix, cartMix } from "@/components/promo/ChannelMix";
import { QtyStepper, setBundleQty } from "@/pages/artist/PagesMarket";
import { bandFor, drLabel, DraftPriceMoved, DraftReviewOption, NoDraftAck } from "@/components/promo/DraftReview";

const DRAFT_KEY = "cm_cart_draft";
const readDraft = () => { try { return JSON.parse(sessionStorage.getItem(DRAFT_KEY) || "null"); } catch { return null; } };

const GENRES = ["Punjabi", "Hindi", "Bollywood", "Pop", "Hip-Hop / Rap", "R&B", "Indie", "Regional", "Other"];
const CONTENTS = ["Let Influencer Decide", "Lip Sync", "Story-Based Concept", "Other"];
const MAX_SONG_MB = 50;

const fmtBytes = (n) => n < 1024 * 1024 ? `${(n / 1024).toFixed(1)} KB` : `${(n / (1024 * 1024)).toFixed(1)} MB`;

export default function CampaignCart() {
  const synced = useCartSynced();
  if (!synced) return <div className="p-8 text-slate-400" data-testid="cart-loading">Loading your cart…</div>;
  return <CartInner />;
}

const DEFAULT_BRIEF = { song_name: "", instagram_song_link: "", is_released: true, release_date: "", song_file_url: "", song_file_name: "", song_file_size: 0, song_parts: [{ label: "Option 1", start: "", end: "" }], song_moments: [], content_requirement: "Let Influencer Decide", other_requirement: "", genre: "Punjabi", artist_instagram: "", tagged_accounts: [""] };

function CartHeader({ step }) {
  return (
    <>
      <BackLink to="/artist/influencer-marketing" label="Influencer Marketing" />
      <div className="flex items-start justify-between gap-3 flex-wrap mb-6">
        <div>
          <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-1">Campaign Cart</h1>
          {step && <p className="text-slate-500 text-sm">Step {step} of 3</p>}
        </div>
        <Link to="/artist/influencer-marketing" className="btn-outline text-sm" data-testid="cart-add-more"><Plus className="w-4 h-4" /> Add more creators</Link>
      </div>
    </>
  );
}

function CartInner() {
  const { cart, save } = useCart();
  const minInf = useMinInfluencers();
  const allInfluencers = useCartInfluencers(cart.influencers);
  const allPages = usePagePackages();
  const [saved] = useState(() => readDraft() || cart.draft || null);
  const [step, setStep] = useState(saved?.step || 1);
  const [brief, setBrief] = useState({ ...DEFAULT_BRIEF, ...(saved?.brief || {}) });
  const [addons, setAddons] = useState(saved?.addons || { draft: false, rush: false });
  const [ndaOk, setNdaOk] = useState(false);
  const [rushAccept, setRushAccept] = useState(!!saved?.rushAccept);
  const [notes, setNotes] = useState(saved?.notes || {});
  const [noDraftAck, setNoDraftAck] = useState(false);
  useEffect(() => { sessionStorage.removeItem(DRAFT_KEY); }, []);
  useEffect(() => {
    const c = readCart();
    if (!c.influencers.length && !c.pages.length) { return; }
    save({ ...c, draft: { brief, addons, rushAccept, step, notes } });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [brief, addons, rushAccept, step, notes]);
  const [wallet, setWallet] = useState({ purchased_credits: 0, bonus_credits: 0, total_credits: 0 });
  const [prices, setPrices] = useState({ rush_addon_credits: null });
  const [uploading, setUploading] = useState(false);
  const [uploadPct, setUploadPct] = useState(0);
  const [previewUrl, setPreviewUrl] = useState("");
  const [audioDuration, setAudioDuration] = useState(null);
  const fileRef = useRef(null);
  const audioRef = useRef(null);
  const nav = useNavigate();

  useEffect(() => {
    api.get("/wallet").then(r => setWallet(r.data));
    api.get("/addon-pricing").then(r => setPrices(r.data)).catch(() => {});
  }, []);

  const influencers = allInfluencers.filter(i => cart.influencers.includes(i.id));
  const pages = cart.pages.map(id => allPages.find(p => p.id === id)).filter(Boolean);
  const bundleRows = [...new Map(pages.map(p => [p.id, p])).values()];
  const bundleQty = (id) => cart.pages.filter(x => x === id).length;
  const infBlocked = influencerBlocked(cart.influencers.length, minInf);
  useEffect(() => { if (infBlocked && step > 1) setStep(1); }, [infBlocked, step]);
  const remove = (type, id) => save({ ...cart, [type]: cart[type].filter(x => x !== id) });
  const lines = cartLines(cart, influencers);
  const picks = channelPicks(cart, influencers);
  const infCredits = lines.reduce((s, l) => s + (l.credits || 0), 0);

  const baseCredits = infCredits + pages.reduce((s, p) => s + (p.credits || 0), 0);
  const drQuote = bandFor(prices.draft_review_bands, cart.influencers.length);
  const draftOn = !!addons.draft && !!drQuote;
  const draftCredits = draftOn ? drQuote.credits : 0;
  const priceMoved = draftOn && addons.draft_seen != null && addons.draft_seen !== drQuote.credits;
  const setDraft = (on) => setAddons({ ...addons, draft: on, draft_seen: on ? drQuote.credits : null });
  const rushCredits = addons.rush ? (prices.rush_addon_credits || 0) : 0;
  const total = baseCredits + draftCredits + rushCredits;
  const needAck = cart.influencers.length > 0 && !draftOn;
  useEffect(() => { if (priceMoved) toast.warning(`Draft review is now ${drQuote.credits} credits for ${drQuote.creators} creators`); }, [priceMoved, drQuote?.credits]); // eslint-disable-line

  const handleFile = async (file) => {
    if (!file) return;
    const ext = file.name.split(".").pop().toLowerCase();
    if (!["mp3", "wav"].includes(ext)) {
      toast.error("Only .mp3 and .wav files are supported");
      return;
    }
    if (file.size > MAX_SONG_MB * 1024 * 1024) {
      toast.error(`File too large. Max size is ${MAX_SONG_MB}MB`);
      return;
    }
    setUploading(true); setUploadPct(0);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const { data } = await api.post("/campaigns/song-upload", fd, {
        headers: { "Content-Type": "multipart/form-data" },
        onUploadProgress: (e) => {
          if (e.total) setUploadPct(Math.round((e.loaded / e.total) * 100));
        },
      });
      setBrief(prev => ({ ...prev, song_file_url: data.storage_key, song_file_name: data.file_name, song_file_size: data.size }));
      const audioRes = await api.get(`/campaigns/song?key=${encodeURIComponent(data.storage_key)}`, { responseType: "blob" });
      const url = URL.createObjectURL(audioRes.data);
      setPreviewUrl(url);
      toast.success("Uploaded — you can play the file below");
    } catch (err) {
      toast.error(err.response?.data?.detail || "Upload failed");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const clearFile = () => {
    setBrief(prev => ({ ...prev, song_file_url: "", song_file_name: "", song_file_size: 0 }));
    setAudioDuration(null);
    if (previewUrl) { URL.revokeObjectURL(previewUrl); setPreviewUrl(""); }
  };

  useEffect(() => () => { if (previewUrl) URL.revokeObjectURL(previewUrl); }, [previewUrl]);

  const submit = async () => {
    try {
      const { data } = await api.post("/campaigns", {
        influencer_ids: cart.influencers, channel_picks: picks, page_package_ids: cart.pages,
        brief: {
          ...brief,
          tagged_accounts: brief.tagged_accounts.filter(x => x),
          song_parts: (brief.song_parts || []).filter(p => p && p.start && p.end),
          release_date: brief.is_released ? "" : brief.release_date,
          song_file_url: brief.is_released ? "" : brief.song_file_url,
          song_file_name: brief.is_released ? "" : brief.song_file_name,
          song_file_size: brief.is_released ? 0 : brief.song_file_size,
        },
        addons: { rush: !!addons.rush, draft: draftOn }, rush_terms_accepted: rushAccept,
        draft_review_credits: draftOn ? drQuote.credits : null, no_draft_ack: needAck && noDraftAck,
        creator_notes: Object.fromEntries(Object.entries(notes).filter(([k, v]) => cart.influencers.includes(k) && v.trim())),
      });
      toast.success("Campaign submitted! Credits deducted.");
      allowLeave();
      save({ ...EMPTY_CART });
      nav(`/artist/campaigns/${data.campaign_id}?placed=1`);
    } catch (err) { toast.error(formatErr(err.response?.data?.detail)); }
  };

  const [split, setSplit] = useState(null);
  const [goneCount, setGoneCount] = useState(0);
  const canSubmit = brief.song_name && brief.artist_instagram && (!addons.rush || rushAccept) && total > 0 && !infBlocked && minInf !== null && split?.ok && goneCount === 0 && !priceMoved && (!needAck || noDraftAck);

  if (cart.influencers.length === 0 && cart.pages.length === 0) return (
    <div className="p-8"><CartHeader /><div className="card p-10 text-center text-slate-400" data-testid="cart-empty">Your cart is empty. Add influencers or page packages to start.</div></div>
  );

  return (
    <div className="p-8 max-w-5xl">
      <CartHeader step={step} />

      {step === 1 && (
        <div className="space-y-4">
          <UnavailableInCart ids={cart.influencers} onChange={setGoneCount} onRemove={(id) => save({ ...cart, influencers: cart.influencers.filter(x => x !== id) })} />
          <div className="card p-6">
            <div className="flex items-center justify-between mb-4 gap-2 flex-wrap">
              <h3 className="font-heading font-bold">Selected Influencers</h3>
              <span className={`text-xs font-bold px-2.5 py-1 rounded-full ${infBlocked ? "bg-amber-100 text-amber-800" : "bg-emerald-100 text-emerald-700"}`} data-testid="cart-influencer-count">{influencerNeedText(cart.influencers.length, minInf)}</span>
            </div>
            {lines.map(({ inf: i, ...c }) => (
              <div key={`${i.id}-${c.id}`} className="flex items-center justify-between py-2 border-b border-slate-50 last:border-0" data-testid={`cart-line-${i.id}-${c.id}`}>
                <div className="flex items-center gap-3"><CreatorAvatar name={i.name} src={i.photo_url || i.profile_image} size={40} testid={`cart-avatar-${i.id}-${c.id}`} /><div><div className="font-semibold text-sm">{i.name} <span className="ml-1 text-xs font-medium text-slate-500" data-testid={`cart-line-platform-${i.id}-${c.id}`}>{c.platform}</span></div><div className="text-xs text-slate-500">{c.handle ? `@${String(c.handle).replace(/^@/, "")}` : i.username}</div></div></div>
                <div className="flex items-center gap-3"><span className="font-mono font-bold cm-gradient-text">{c.credits}</span><button onClick={() => save(toggleChannel(cart, i, c.id))} aria-label={`Remove ${i.name} · ${c.platform} · ${c.credits} credits`} className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-red-600 border border-slate-200 hover:border-red-200 rounded-full px-2.5 py-1 transition-colors" data-testid={`cart-remove-line-${i.id}-${c.id}`}><X className="w-3.5 h-3.5" />Remove</button></div>
              </div>
            ))}
            {lines.length > cart.influencers.length && <div className="text-xs text-slate-500 pt-2" data-testid="cart-distinct-note">{lines.length} promos from {cart.influencers.length} creator{cart.influencers.length === 1 ? "" : "s"}. The minimum counts different creators, not promos.</div>}
            {influencers.length === 0 && <div className="text-sm text-slate-400 text-center py-4">No influencers selected</div>}
          </div>
          <div className="card p-6">
            <h3 className="font-heading font-bold mb-4">Selected Page Bundles ({pages.length})</h3>
            {bundleRows.map(p => (
              <div key={p.id} className="flex items-center justify-between gap-3 py-2 border-b border-slate-50 last:border-0 flex-wrap" data-testid={`cart-page-${p.id}`}>
                <div><div className="font-semibold text-sm">{p.title}</div><div className="text-xs text-slate-500">{p.category}{p.category ? " · " : ""}{p.credits} credits each</div></div>
                <div className="flex items-center gap-3"><QtyStepper qty={bundleQty(p.id)} onChange={(n) => save({ ...cart, pages: setBundleQty(cart, p.id, Math.max(1, n)) })} testid={`cart-qty-${p.id}`} /><span className="font-mono font-bold cm-gradient-text" data-testid={`cart-page-total-${p.id}`}>{p.credits * bundleQty(p.id)}</span><button onClick={() => remove("pages", p.id)} aria-label={`Remove ${p.title}`} className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-red-600 border border-slate-200 hover:border-red-200 rounded-full px-2.5 py-1 transition-colors" data-testid={`cart-remove-page-${p.id}`}><X className="w-3.5 h-3.5" />Remove</button></div>
              </div>
            ))}
            {pages.length === 0 && <div className="text-sm text-slate-400 text-center py-4">No pages selected</div>}
          </div>
          {draftOn && <div className="card p-4 flex justify-between text-sm" data-testid="cart-draft-line"><span>{drLabel(drQuote)}</span><span className="font-mono font-bold cm-gradient-text">{drQuote.credits}</span></div>}
          {priceMoved && <DraftPriceMoved from={addons.draft_seen} q={drQuote} onOk={() => setAddons({ ...addons, draft_seen: drQuote.credits })} />}
          <ChannelMix mix={cartMix(lines, pages)} total={baseCredits + draftCredits} balance={wallet.total_credits ?? null} returnTo={() => { sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ brief, addons, step, rushAccept, notes })); sessionStorage.setItem("cm_return_to", "/artist/cart"); }} />
          <button onClick={() => setStep(2)} disabled={infBlocked} className="btn-primary w-full justify-center disabled:opacity-40 disabled:cursor-not-allowed disabled:pointer-events-none" data-testid="cart-continue-brief">Continue to Brief →</button>
          <MinInfluencerHint count={cart.influencers.length} className="text-center" />
        </div>
      )}

      {step === 2 && (
        <div className="card p-6 space-y-3">
          <h3 className="font-heading font-bold text-lg mb-2">Campaign Brief</h3>
          <input placeholder="Song Name *" className="input-field" value={brief.song_name} onChange={e => setBrief({...brief, song_name: e.target.value})} data-testid="brief-song-name" />

          <div className="flex gap-2">
            <button onClick={() => setBrief({...brief, is_released: true})} className={`chip ${brief.is_released ? 'active' : ''}`} data-testid="brief-released-btn">Released</button>
            <button onClick={() => setBrief({...brief, is_released: false})} className={`chip ${!brief.is_released ? 'active' : ''}`} data-testid="brief-unreleased-btn">Unreleased</button>
          </div>

          {brief.is_released ? (
            <input placeholder="Instagram Song/Audio Link" className="input-field" value={brief.instagram_song_link} onChange={e => setBrief({...brief, instagram_song_link: e.target.value})} data-testid="brief-ig-song-link" />
          ) : (
            <div className="space-y-3">
              <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl text-xs text-amber-800" data-testid="brief-confidentiality-notice">
                Unreleased music uploaded to Cross Media will be treated as confidential and used only for campaign planning and execution purposes.
              </div>

              {!brief.song_file_url && <div className="mb-3"><NdaBox checked={ndaOk} onChange={setNdaOk} testid="cart-nda" /></div>}
              {!brief.song_file_url ? (
                <label onClick={e => { if (!ndaOk) { e.preventDefault(); toast.error("Tick the confidentiality box before uploading"); } }} className={`flex flex-col items-center justify-center gap-2 border-2 border-dashed rounded-2xl p-6 cursor-pointer transition ${uploading ? "border-pink-300 bg-pink-50" : "border-slate-200 hover:border-pink-300"}`} data-testid="brief-song-upload-drop">
                  {uploading ? (
                    <>
                      <Loader2 className="w-8 h-8 text-pink-600 animate-spin" />
                      <div className="text-sm font-semibold text-slate-700">Uploading… {uploadPct}%</div>
                      <div className="w-full max-w-xs h-2 bg-slate-100 rounded-full overflow-hidden">
                        <div className="h-full cm-gradient transition-all duration-200" style={{ width: `${uploadPct}%` }} />
                      </div>
                    </>
                  ) : (
                    <>
                      <div className="w-12 h-12 rounded-full cm-gradient flex items-center justify-center">
                        <Upload className="w-5 h-5 text-white" />
                      </div>
                      <div className="text-sm font-semibold text-slate-700">Upload your unreleased song</div>
                      <div className="text-xs text-slate-500">.mp3 or .wav · max {MAX_SONG_MB}MB · stored securely, shared only with our team</div>
                    </>
                  )}
                  <input ref={fileRef} type="file" hidden accept=".mp3,.wav,audio/mpeg,audio/wav,audio/x-wav" disabled={uploading} onChange={e => handleFile(e.target.files[0])} />
                </label>
              ) : (
                <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 space-y-3" data-testid="brief-song-preview">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-full bg-emerald-500 flex items-center justify-center shrink-0">
                      <CheckCircle2 className="w-5 h-5 text-white" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 text-sm font-heading font-bold text-emerald-900 truncate">
                        <Music className="w-4 h-4 shrink-0" /> {brief.song_file_name}
                      </div>
                      <div className="text-xs text-emerald-700">{fmtBytes(brief.song_file_size)} · confidential</div>
                    </div>
                    <button onClick={clearFile} className="text-slate-400 hover:text-red-500" title="Replace file" data-testid="brief-song-clear">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                  {previewUrl && (
                    <audio
                      ref={audioRef}
                      controls
                      className="w-full"
                      src={previewUrl}
                      onLoadedMetadata={e => setAudioDuration(e.currentTarget.duration)}
                      data-testid="brief-song-audio"
                    />
                  )}
                </div>
              )}

              <div>
                <label className="text-xs font-bold text-slate-500 uppercase tracking-wide">Planned Release Date</label>
                <input
                  type="date"
                  className="input-field mt-1"
                  value={brief.release_date}
                  onChange={e => setBrief({...brief, release_date: e.target.value})}
                  min={new Date().toISOString().split("T")[0]}
                  data-testid="brief-release-date"
                />
                <div className="text-xs text-slate-400 mt-1">When you plan to publish this song. Helps us schedule delivery windows.</div>
              </div>
            </div>
          )}

          <SongPartPicker
            parts={brief.song_parts}
            onChange={parts => setBrief({ ...brief, song_parts: parts })}
            audioRef={audioRef}
            audioDuration={audioDuration}
          />

          <select className="input-field" value={brief.content_requirement} onChange={e => setBrief({...brief, content_requirement: e.target.value})} data-testid="brief-content">
            {CONTENTS.map(c => <option key={c}>{c}</option>)}
          </select>
          {brief.content_requirement === "Other" && <textarea placeholder="Describe your requirement" className="input-field" value={brief.other_requirement} onChange={e => setBrief({...brief, other_requirement: e.target.value})} />}
          <select className="input-field" value={brief.genre} onChange={e => setBrief({...brief, genre: e.target.value})} data-testid="brief-genre">
            {GENRES.map(g => <option key={g}>{g}</option>)}
          </select>
          <input placeholder="Artist Instagram Handle *" className="input-field" value={brief.artist_instagram} onChange={e => setBrief({...brief, artist_instagram: e.target.value.startsWith('@') ? e.target.value : '@' + e.target.value})} data-testid="brief-artist-handle" />
          <div className="text-xs font-bold text-slate-500 uppercase">Accounts to Tag</div>
          {brief.tagged_accounts.map((a, i) => (
            <input key={i} placeholder="@account" className="input-field" value={a} onChange={e => { const t = [...brief.tagged_accounts]; t[i] = e.target.value; setBrief({...brief, tagged_accounts: t}); }} />
          ))}
          <button onClick={() => setBrief({...brief, tagged_accounts: [...brief.tagged_accounts, ""]})} className="text-xs font-semibold text-pink-600">+ Add another account</button>
          {influencers.length > 0 && (
            <div className="pt-3 space-y-2" data-testid="brief-creator-notes">
              <div className="text-xs font-bold text-slate-500 uppercase">Note for a specific creator (optional)</div>
              <div className="text-xs text-slate-400">The brief above goes to everyone. A note here is seen only by that creator.</div>
              {influencers.map(i => (
                <div key={i.id} className="flex items-center gap-2">
                  <span className="text-sm font-semibold w-40 shrink-0 truncate">{i.name}</span>
                  <input className="input-field text-sm" maxLength={1000} placeholder="Anything specific to this creator" value={notes[i.id] || ""} onChange={e => setNotes({ ...notes, [i.id]: e.target.value })} data-testid={`brief-note-${i.id}`} />
                </div>
              ))}
            </div>
          )}
          <div className="flex gap-2 pt-4">
            <button onClick={() => setStep(1)} className="btn-outline">Back</button>
            <button onClick={() => setStep(3)} disabled={!isSongPartValid(brief.song_parts[0], audioDuration) || (brief.song_parts[1] && !isSongPartValid(brief.song_parts[1], audioDuration))} className="btn-primary flex-1 justify-center disabled:opacity-40" data-testid="brief-continue">Continue to Add-ons →</button>
          </div>
        </div>
      )}

      {step === 3 && (
        <div className="space-y-4">
          <div className="card p-6 space-y-3">
            <h3 className="font-heading font-bold text-lg">Optional Add-ons</h3>
            {drQuote && <DraftReviewOption q={drQuote} checked={draftOn} onChange={setDraft} />}
            {priceMoved && <DraftPriceMoved from={addons.draft_seen} q={drQuote} onOk={() => setAddons({ ...addons, draft_seen: drQuote.credits })} />}
            {needAck && <NoDraftAck checked={noDraftAck} onChange={setNoDraftAck} />}
            {prices.rush_addon_credits != null && <label className="flex items-start gap-3 p-4 rounded-xl border border-slate-200 cursor-pointer hover:border-pink-300" data-testid="addon-rush">
              <input type="checkbox" checked={addons.rush} onChange={e => setAddons({...addons, rush: e.target.checked})} className="mt-1" />
              <div className="flex-1"><div className="flex items-center gap-2"><Zap className="w-4 h-4 text-orange-500" /><b className="font-heading">🚨 24–48 Hour Rush Release</b></div><div className="text-xs text-slate-500">+{prices.rush_addon_credits} credits. Requires 7–8 day advance notice.</div></div>
            </label>}
            {addons.rush && prices.rush_addon_credits != null && (
              <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 space-y-2">
                <div className="text-xs text-amber-900">
                  <b>Rush T&C:</b> Requires 7–8 day advance notice · 24–48hr release target · Subject to creator availability & Cross Media approval · Additional revisions NOT included · Reshoot/recreation NOT included · Scope changes separately chargeable.
                </div>
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={rushAccept} onChange={e => setRushAccept(e.target.checked)} data-testid="rush-tnc" />
                  <span>I have read and agree to the Terms & Conditions for 24–48 Hour Rush Delivery.</span>
                </label>
              </div>
            )}
          </div>

          <div className="card p-6">
            <h3 className="font-heading font-bold text-lg mb-3">Review & Total</h3>
            <div className="space-y-2 text-sm">
              <div className="flex justify-between"><span className="text-slate-500">Song</span><b>{brief.song_name}</b></div>
              {brief.song_parts && brief.song_parts.length > 0 && (
                <div className="text-xs text-slate-600 border-l-2 border-pink-200 pl-3 py-1 space-y-0.5" data-testid="review-song-parts">
                  <div className="font-bold text-slate-500 uppercase tracking-wide text-[10px]">Song part for reels</div>
                  {brief.song_parts.map((p, i) => (
                    <div key={i}>{p.label}: <b className="font-mono">{p.start} → {p.end}</b></div>
                  ))}
                </div>
              )}
              <div className="flex justify-between"><span className="text-slate-500">Influencers ({influencers.length} creators, {lines.length} promos)</span><span className="font-mono">{infCredits}</span></div>
              <div className="flex justify-between"><span className="text-slate-500">Pages ({pages.length})</span><span className="font-mono">{pages.reduce((s,p)=>s+p.credits,0)}</span></div>
              {draftOn && <div className="flex justify-between" data-testid="review-draft-line"><span className="text-slate-500">{drLabel(drQuote)}</span><span className="font-mono">{draftCredits}</span></div>}
              {addons.rush && <div className="flex justify-between" data-testid="review-rush-line"><span className="text-slate-500">Rush Release</span><span className="font-mono">{rushCredits}</span></div>}
              <div className="flex justify-between pt-3 border-t border-slate-200 font-bold text-lg"><span>Total Credits</span><span className="cm-gradient-text font-mono text-2xl">{total.toLocaleString('en-IN')}</span></div>
              <UnavailableInCart ids={cart.influencers} onChange={setGoneCount} onRemove={(id) => save({ ...cart, influencers: cart.influencers.filter(x => x !== id) })} />
              <WalletSplit influencerIds={cart.influencers} pageIds={cart.pages} rush={!!addons.rush} draft={draftOn} onChange={setSplit} channelPicks={picks} />
            </div>
          </div>

          <ChannelMix mix={cartMix(lines, pages)} total={total} balance={wallet.total_credits ?? null} short={split ? (split.ok ? 0 : split.short) : null}
            returnTo={() => { sessionStorage.setItem(DRAFT_KEY, JSON.stringify({ brief, addons, step, rushAccept, notes })); sessionStorage.setItem("cm_return_to", "/artist/cart"); }} />
          <div className="flex gap-2">
            <button onClick={() => setStep(2)} className="btn-outline">Back</button>
            <button disabled={!canSubmit} onClick={submit} className="btn-primary flex-1 justify-center disabled:opacity-40 disabled:cursor-not-allowed disabled:pointer-events-none" data-testid="campaign-submit-btn">Confirm & Submit Campaign</button>
          </div>
          <MinInfluencerHint count={cart.influencers.length} className="text-right" />
        </div>
      )}
    </div>
  );
}
