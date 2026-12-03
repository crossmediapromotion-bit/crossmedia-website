import { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { ProfilePhotoField } from "@/components/creator/ProfilePhotoField";
import { RateRequestPanel } from "@/components/creator/RateRequestPanel";
import { Completeness, DetailsForm, ChannelsForm, AvgViewsForm, AvailabilityForm } from "@/components/creator/MyProfileParts";

export function PhotoBanner({ p }) {
  if (!p || p.directory_visible) return null;
  return (
    <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800 mb-6" data-testid="photo-missing-banner">
      <b>You're hidden from the creator directory</b> until you upload a profile photo.
      {p.photo_status === "removed" && p.photo_removed_reason && <> Your last photo was removed: {p.photo_removed_reason}.</>}{" "}
      <a href="/creator/profile" className="font-bold underline" data-testid="photo-banner-link">Upload a photo</a>
    </div>
  );
}

export default function CreatorProfile() {
  const [p, setP] = useState(null);
  const [mp, setMp] = useState(null);
  const load = () => { api.get("/creator/profile").then(r => setP(r.data)); api.get("/creator/my-profile").then(r => setMp(r.data)); };
  useEffect(() => { load(); }, []);
  if (!p || !mp) return <div className="p-8 text-slate-400">Loading…</div>;
  return (
    <div className="p-6 md:p-8 max-w-3xl space-y-6" data-testid="creator-profile-page">
      <h1 className="text-3xl font-heading font-extrabold text-slate-900">My Profile</h1>
      <Completeness c={mp.completeness} />
      <PhotoBanner p={p} />
      <div className="rounded-2xl border border-[#EDEDF0] bg-white p-5">
        <ProfilePhotoField value={p.profile_photo} onChange={() => load()} uploadPath="/creator/profile-photo" name={p.name} handle={p.instagram} testid="creator-profile-photo" />
      </div>
      <DetailsForm key={`d${mp.name}`} p={mp} onSaved={load} />
      <ChannelsForm key={JSON.stringify(mp.channels)} p={mp} onSaved={load} />
      <AvgViewsForm key={JSON.stringify(mp.avg_views)} p={mp} onSaved={load} />
      <AvailabilityForm key={mp.availability.changed_at || "a"} p={mp} onSaved={load} />
      <RateRequestPanel />
      <a href="/creator/earnings" className="text-sm text-pink-600 font-semibold" data-testid="mp-payout-link">Payout details (bank, UPI, PAN) → Wallet</a>
    </div>
  );
}
