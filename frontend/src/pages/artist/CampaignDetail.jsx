import { useEffect, useState } from "react";
import { useParams, Link, useSearchParams } from "react-router-dom";
import api from "@/lib/api";
import { toast } from "sonner";
import { BackLink } from "@/components/nav/BackLink";
import { ExternalLink, Check, MessageCircle, FileEdit, GitCompare, Play } from "lucide-react";
import { CampaignCreators } from "@/components/promo/CampaignCreators";
import { ChannelMix } from "@/components/promo/ChannelMix";
import { DraftReviewPanel } from "@/components/promo/DraftReview";
import { BoughtBundles } from "@/components/promo/BoughtBundles";
import { InstagramLink } from "@/components/InstagramLink";

function isVideoUrl(url = "") {
  return /\.(mp4|webm|mov|m4v|ogg)(\?|$)/i.test(url);
}
function isImageUrl(url = "") {
  return /\.(png|jpe?g|gif|webp|svg)(\?|$)/i.test(url);
}
function isYouTube(url = "") {
  return /(youtu\.be|youtube\.com)/i.test(url);
}
function youtubeEmbed(url) {
  try {
    const u = new URL(url);
    let id = u.searchParams.get("v");
    if (!id && u.hostname.includes("youtu.be")) id = u.pathname.slice(1);
    return id ? `https://www.youtube.com/embed/${id}` : url;
  } catch { return url; }
}

function DraftPreview({ url, poster }) {
  if (!url) return <div className="aspect-video bg-slate-100 rounded-lg flex items-center justify-center text-slate-400 text-xs">No preview</div>;
  if (isVideoUrl(url)) {
    return <video src={url} poster={poster || undefined} controls preload="metadata" className="w-full aspect-video rounded-lg bg-black" data-testid="draft-video-player" />;
  }
  if (isYouTube(url)) {
    return <iframe title="Draft" src={youtubeEmbed(url)} className="w-full aspect-video rounded-lg" allow="autoplay; encrypted-media" allowFullScreen />;
  }
  if (isImageUrl(url)) {
    return <img src={url} alt="draft" className="w-full aspect-video object-cover rounded-lg bg-slate-100" />;
  }
  // Fallback: preview thumbnail card + external link
  return (
    <a href={url} target="_blank" rel="noreferrer" className="block aspect-video rounded-lg bg-gradient-to-br from-slate-100 to-slate-200 flex items-center justify-center gap-2 text-sm font-semibold text-slate-700 hover:from-pink-100 hover:to-orange-100">
      <Play className="w-4 h-4" />Open Preview <ExternalLink className="w-3 h-3" />
    </a>
  );
}

export default function ArtistCampaignDetail() {
  const { cid } = useParams();
  const [sp] = useSearchParams();
  const placed = sp.get("placed") === "1";
  const [camp, setCamp] = useState(null);
  const [note, setNote] = useState({});
  const [compare, setCompare] = useState({ open: null, left: null, right: null }); // delivery_id, draft ids

  const load = () => api.get(`/campaigns/${cid}`).then(r => setCamp(r.data)).catch(() => setCamp(false));
  useEffect(() => { load(); }, [cid]);

  const action = async (draftId, act) => {
    try { await api.post(`/campaigns/${cid}/drafts/${draftId}/action`, { action: act, note: note[draftId] || "" });
      toast.success(act === "approve" ? "Draft approved" : "Changes requested"); load(); }
    catch { toast.error("Failed"); }
  };

  if (camp === false) return <div className="p-8"><BackLink to="/artist/campaigns" label="My Campaigns" /><div className="text-slate-500" data-testid="campaign-not-found">This campaign could not be found.</div></div>;
  if (!camp) return <div className="p-8 text-slate-400">Loading…</div>;
  const draftsByDelivery = (camp.drafts || []).reduce((a, d) => { (a[d.delivery_id] = a[d.delivery_id] || []).push(d); return a; }, {});
  Object.values(draftsByDelivery).forEach(list => list.sort((a, b) => a.version - b.version));

  return (
    <div className="p-8">
      <BackLink to="/artist/campaigns" label="My Campaigns" />
      <div className="mb-6">
        <div className="flex items-center gap-3 mb-2"><h1 className="text-3xl font-heading font-extrabold">{camp.brief?.song_name}</h1><span className={`status-badge ${camp.status}`}>{camp.status?.replace(/_/g, " ")}</span></div>
        <div className="text-slate-500 text-sm">{camp.brief?.genre} • {camp.total_credits} credits{camp.addon_credits > 0 ? ` (${camp.base_credits} for creators and pages + ${camp.addon_credits} for add-ons)` : ""} • {camp.deliveries?.filter(d => !["Cancelled", "Creator unavailable"].includes(d.status)).length} deliveries</div>
      </div>
      {placed && (
        <div className="mb-4 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900" data-testid="order-confirmation">
          <b>Order confirmed.</b> {camp.total_credits?.toLocaleString("en-IN")} credits were taken from your wallet. Here is what you booked.
        </div>
      )}
      <div className="mb-6 max-w-3xl"><ChannelMix mix={camp.channel_mix} total={camp.channel_mix?.total ?? camp.total_credits} progress={!placed} /></div>
      <DraftReviewPanel cid={camp.id} onChange={load} />
      <CampaignCreators cid={camp.id} onChange={load} />
      <BoughtBundles cid={camp.id} />

      <div className="space-y-4">
        {(camp.deliveries || []).map(d => {
          const drafts = draftsByDelivery[d.id] || [];
          const inCompare = compare.open === d.id;
          const leftDraft = drafts.find(x => x.id === compare.left);
          const rightDraft = drafts.find(x => x.id === compare.right);
          return (
            <div key={d.id} className="card p-5" data-testid={`artist-delivery-${d.id}`}>
              <div className="flex items-start justify-between mb-3">
                <div><div className="font-heading font-bold">{d.name}</div><div className="text-xs text-slate-500">{d.handle ? <InstagramLink handle={d.handle} size={16} showHandle testid={`camp-ig-${d.id || d.ref_id}`} /> : (d.type === "page_package" ? "Pages bundle" : d.type)}</div></div>
                <div className="flex items-center gap-2">
                  <span className={`status-badge ${d.status?.toLowerCase().replace(/ /g, "-")}`}>{d.status}</span>
                  {d.live_link && <a href={d.live_link} target="_blank" rel="noreferrer" className="text-xs text-pink-600 font-semibold flex items-center gap-1">View Post <ExternalLink className="w-3 h-3" /></a>}
                </div>
              </div>

              {drafts.length > 0 && (
                <div className="border-t border-slate-100 pt-3 space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="text-xs font-bold text-slate-500 uppercase">Drafts ({drafts.length})</div>
                    {drafts.length >= 2 && (
                      <button
                        onClick={() => setCompare(inCompare
                          ? { open: null, left: null, right: null }
                          : { open: d.id, left: drafts[drafts.length - 2].id, right: drafts[drafts.length - 1].id })}
                        className={`text-xs font-semibold flex items-center gap-1 ${inCompare ? "text-slate-500" : "text-pink-600"}`}
                        data-testid={`compare-toggle-${d.id}`}>
                        <GitCompare className="w-3 h-3" />{inCompare ? "Exit compare" : "Compare versions"}
                      </button>
                    )}
                  </div>

                  {inCompare && leftDraft && rightDraft && (
                    <div className="grid md:grid-cols-2 gap-3 p-3 bg-slate-50 rounded-xl" data-testid={`compare-view-${d.id}`}>
                      {[["left", leftDraft], ["right", rightDraft]].map(([side, dr]) => (
                        <div key={side}>
                          <div className="flex items-center justify-between mb-2">
                            <div className="text-xs font-bold text-slate-600">{side === "left" ? "Before" : "After"} — V{dr.version}</div>
                            <select value={compare[side]} onChange={e => setCompare({...compare, [side]: e.target.value})} className="input-field text-xs py-1 w-auto" data-testid={`compare-select-${side}-${d.id}`}>
                              {drafts.map(x => <option key={x.id} value={x.id}>{`V${x.version}`}</option>)}
                            </select>
                          </div>
                          <DraftPreview url={dr.file_url} poster={dr.poster_url} />
                          <div className="text-xs text-slate-500 mt-2 italic">{dr.admin_note || "No admin note."}</div>
                        </div>
                      ))}
                    </div>
                  )}

                  {!inCompare && drafts.map(dr => (
                    <div key={dr.id} className="p-3 bg-slate-50 rounded-xl">
                      <div className="grid md:grid-cols-[240px_1fr] gap-4">
                        <div>
                          <DraftPreview url={dr.file_url} poster={dr.poster_url} />
                        </div>
                        <div>
                          <div className="flex items-center justify-between mb-2">
                            <div className="flex items-center gap-2 text-sm"><FileEdit className="w-4 h-4 text-pink-600" /><b>Draft V{dr.version}</b><a href={dr.file_url} target="_blank" rel="noreferrer" className="text-pink-600 text-xs">Open <ExternalLink className="inline w-3 h-3" /></a></div>
                            <span className={`status-badge ${dr.status.replace(/_/g, "-")}`}>{dr.status.replace(/_/g, " ")}</span>
                          </div>
                          {dr.admin_note && <div className="text-xs text-slate-500 italic mb-2">Admin: {dr.admin_note}</div>}
                          {dr.artist_note && <div className="text-xs text-slate-700 mb-2">Your note: {dr.artist_note}</div>}
                          {dr.status === "pending_review" && (
                            <div className="space-y-2">
                              <textarea placeholder="Optional feedback…" rows={2} value={note[dr.id] || ""} onChange={e => setNote({...note, [dr.id]: e.target.value})} className="input-field text-xs" data-testid={`draft-note-${dr.id}`} />
                              <div className="flex gap-2">
                                <button onClick={() => action(dr.id, "approve")} className="btn-primary text-xs" data-testid={`draft-approve-${dr.id}`}><Check className="w-3 h-3" />Approve</button>
                                <button onClick={() => action(dr.id, "request_changes")} className="btn-outline text-xs" data-testid={`draft-changes-${dr.id}`}><MessageCircle className="w-3 h-3" />Request Changes</button>
                              </div>
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
