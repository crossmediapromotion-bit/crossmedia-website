import { useMemo, useState } from "react";
import { Plus, X, Play } from "lucide-react";

const RX = /^(\d{1,2}):([0-5]\d)$/;

export const parseTs = (s) => {
  if (!s) return null;
  const m = String(s).trim().match(RX);
  if (!m) return null;
  return parseInt(m[1], 10) * 60 + parseInt(m[2], 10);
};

export const fmtTs = (sec) => {
  if (sec == null || isNaN(sec)) return "";
  const s = Math.max(0, Math.floor(sec));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

const MIN_LEN = 10, MAX_LEN = 90;

// One row: start/end + optional "Set start", "Set end", "Preview segment" hooks
function TimestampRow({ value, onChange, onRemove, label, audioRef, audioDuration }) {
  const [preview, setPreview] = useState(false);
  const startSec = parseTs(value.start);
  const endSec = parseTs(value.end);
  const errors = [];
  if (value.start && startSec == null) errors.push("Start must be m:ss");
  if (value.end && endSec == null) errors.push("End must be m:ss");
  if (startSec != null && endSec != null) {
    if (endSec <= startSec) errors.push("End must be after start");
    else {
      const len = endSec - startSec;
      if (len < MIN_LEN) errors.push(`Segment must be ≥ ${MIN_LEN}s (currently ${len}s)`);
      if (len > MAX_LEN) errors.push(`Segment must be ≤ ${MAX_LEN}s (currently ${len}s)`);
    }
  }
  if (audioDuration && startSec != null && startSec > audioDuration) errors.push(`Start exceeds file length (${fmtTs(audioDuration)})`);
  if (audioDuration && endSec != null && endSec > audioDuration) errors.push(`End exceeds file length (${fmtTs(audioDuration)})`);

  const setFromAudio = (which) => {
    const a = audioRef?.current;
    if (!a) return;
    const t = fmtTs(a.currentTime);
    onChange({ ...value, [which]: t });
  };

  const previewSegment = () => {
    const a = audioRef?.current;
    if (!a || startSec == null || endSec == null || errors.length) return;
    a.currentTime = startSec;
    a.play();
    setPreview(true);
    const stopAt = () => {
      if (a.currentTime >= endSec) {
        a.pause();
        setPreview(false);
        a.removeEventListener("timeupdate", stopAt);
      }
    };
    a.addEventListener("timeupdate", stopAt);
  };

  return (
    <div className="space-y-1.5" data-testid={`song-part-row-${label.toLowerCase().replace(/[^a-z0-9]/g, "-")}`}>
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-slate-600">{label}</span>
        {onRemove && (
          <button type="button" onClick={onRemove} className="text-slate-400 hover:text-red-500" title="Remove" data-testid="song-part-remove">
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </div>
      <div className="grid grid-cols-2 gap-2">
        <div>
          <input
            placeholder="0:45"
            className="input-field font-mono"
            value={value.start}
            onChange={e => onChange({ ...value, start: e.target.value })}
            aria-label={`${label} start`}
            data-testid={`${label.toLowerCase().replace(/[^a-z0-9]/g, "-")}-start`}
          />
          {audioRef?.current && (
            <button type="button" onClick={() => setFromAudio("start")} className="mt-1 text-[11px] font-semibold text-pink-600 hover:underline" data-testid="set-start-btn">
              Set start
            </button>
          )}
        </div>
        <div>
          <input
            placeholder="1:15"
            className="input-field font-mono"
            value={value.end}
            onChange={e => onChange({ ...value, end: e.target.value })}
            aria-label={`${label} end`}
            data-testid={`${label.toLowerCase().replace(/[^a-z0-9]/g, "-")}-end`}
          />
          {audioRef?.current && (
            <button type="button" onClick={() => setFromAudio("end")} className="mt-1 text-[11px] font-semibold text-pink-600 hover:underline" data-testid="set-end-btn">
              Set end
            </button>
          )}
        </div>
      </div>
      {audioRef?.current && startSec != null && endSec != null && errors.length === 0 && (
        <button type="button" onClick={previewSegment} className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-600 hover:underline" data-testid="preview-segment-btn">
          <Play className="w-3 h-3" /> {preview ? "Playing…" : "Preview segment"}
        </button>
      )}
      {errors.length > 0 && (
        <div className="text-xs text-red-600" data-testid={`${label.toLowerCase().replace(/[^a-z0-9]/g, "-")}-error`}>
          {errors[0]}
        </div>
      )}
    </div>
  );
}

export function isSongPartValid(part, audioDuration) {
  if (!part) return false;
  const s = parseTs(part.start), e = parseTs(part.end);
  if (s == null || e == null) return false;
  if (e <= s) return false;
  const len = e - s;
  if (len < MIN_LEN || len > MAX_LEN) return false;
  if (audioDuration && (s > audioDuration || e > audioDuration)) return false;
  return true;
}

export default function SongPartPicker({ parts, onChange, audioRef, audioDuration }) {
  const primary = parts[0] || { label: "Option 1", start: "", end: "" };
  const secondary = parts[1] || null;
  const setPrimary = (v) => onChange([{ ...v, label: "Option 1" }, ...(secondary ? [secondary] : [])]);
  const setSecondary = (v) => onChange([primary, { ...v, label: "Option 2" }]);
  const addSecondary = () => onChange([primary, { label: "Option 2", start: "", end: "" }]);
  const removeSecondary = () => onChange([primary]);

  return (
    <div className="space-y-3" data-testid="song-part-section">
      <div>
        <div className="text-xs font-bold text-slate-500 uppercase tracking-wide">Song Part for Reels</div>
        <div className="text-xs text-slate-400 mt-0.5">Tell influencers which part of the song to use, e.g. the hook or chorus.</div>
      </div>
      <TimestampRow
        value={primary}
        onChange={setPrimary}
        label="Option 1"
        audioRef={audioRef}
        audioDuration={audioDuration}
      />
      {secondary ? (
        <TimestampRow
          value={secondary}
          onChange={setSecondary}
          onRemove={removeSecondary}
          label="Alternate part (Option 2)"
          audioRef={audioRef}
          audioDuration={audioDuration}
        />
      ) : (
        <button type="button" onClick={addSecondary} className="text-xs font-semibold text-pink-600 hover:underline flex items-center gap-1" data-testid="add-second-timestamp">
          <Plus className="w-3 h-3" /> Add second timestamp option
        </button>
      )}
    </div>
  );
}
