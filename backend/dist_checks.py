"""Automated pre-review checks for a distribution release. Real file inspection; never approves."""
import asyncio
import io
import json
import os
import re
import subprocess
import tempfile
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List

from PIL import Image

IST = timezone(timedelta(hours=5, minutes=30))
ISRC_RE = re.compile(r"^[A-Z]{2}-?[A-Z0-9]{3}-?\d{2}-?\d{5}$")
MIN_DAYS = 7
REQUIRED = [("song_title", "song title"), ("release_type", "release type"), ("primary_artist", "primary artist"), ("language", "language"),
            ("primary_genre", "primary genre"), ("release_date", "release date"), ("label_name", "label name"), ("p_line", "℗ line"),
            ("c_line", "© line"), ("instagram", "Instagram profile"), ("singers", "singer(s)"), ("lyricists", "lyricist(s)"),
            ("composers", "composer(s)"), ("music_directors", "music director(s)")]


def check_artwork(data: bytes, name: str, max_bytes: int) -> List[str]:
    if not data:
        return ["No artwork was uploaded. Upload a square JPG or PNG of at least 3000 x 3000 and submit again."]
    out = []
    try:
        img = Image.open(io.BytesIO(data))
        img.verify()
        img = Image.open(io.BytesIO(data))
    except Exception:
        return ["Your artwork file can't be opened. Export it again as JPG or PNG and submit again."]
    if img.format not in ("JPEG", "PNG"):
        out.append(f"Your artwork is a {img.format} file. Platforms need JPG or PNG. Upload a JPG or PNG and submit again.")
    w, h = img.size
    if w != h:
        out.append(f"Your artwork is {w} x {h}. Platforms need a square image. Crop it to a square and submit again.")
    if min(w, h) < 3000:
        out.append(f"Your artwork is {w} x {h}. Platforms need at least 3000 x 3000. Upload a larger file and submit again.")
    if len(data) > max_bytes:
        out.append(f"Your artwork is {len(data) / 1048576:.1f} MB. The limit is {max_bytes // 1048576} MB. Save a smaller file and submit again.")
    return out


def check_audio(data: bytes, name: str) -> List[str]:
    if not data:
        return ["No audio was uploaded. Upload a WAV or MP3 and submit again."]
    ext = (name or "").rsplit(".", 1)[-1].lower()
    with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as f:
        f.write(data)
        path = f.name
    try:
        pr = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path], capture_output=True, text=True, timeout=60)
        info = json.loads(pr.stdout or "{}")
        st = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
        if pr.returncode or not st:
            return ["Your audio file can't be read — it may be damaged. Export it again and submit again."]
        out = []
        fmt = (info.get("format") or {}).get("format_name", "")
        if not ("wav" in fmt or "mp3" in fmt):
            out.append("Your audio isn't a WAV or MP3 file. Export it as WAV (preferred) or MP3 and submit again.")
        sr = int(st.get("sample_rate") or 0)
        if sr not in (44100, 48000):
            out.append(f"Your audio is {sr / 1000:g} kHz. Platforms need 44.1 kHz or 48 kHz. Export it again at 44.1 kHz and submit again.")
        if "wav" in fmt:
            bits = int(st.get("bits_per_sample") or st.get("bits_per_raw_sample") or 0)
            if bits not in (16, 24, 32):
                out.append(f"Your WAV is {bits}-bit. Platforms need 16-bit or 24-bit. Export it again and submit again.")
        elif "mp3" in fmt:
            br = int(st.get("bit_rate") or (info.get("format") or {}).get("bit_rate") or 0)
            if br and br < 256000:
                out.append(f"Your MP3 is {br // 1000} kbps. Platforms need at least 256 kbps (320 kbps or WAV is best). Export it again and submit again.")
        dec = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True, timeout=110)
        errs = [x for x in dec.stderr.splitlines() if x and "max_volume" not in x and "mean_volume" not in x]
        vol = subprocess.run(["ffmpeg", "-i", path, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True, timeout=110).stderr
        m = re.search(r"max_volume:\s*(-?[\d.]+|-inf) dB", vol)
        if dec.returncode or len(errs) > 5:
            out.append("Your audio has errors partway through — it may be damaged. Export it again and submit again.")
        elif not m or m.group(1) == "-inf" or float(m.group(1)) <= -60:
            out.append("Your audio is silent. Check you exported the right file and submit again.")
        return out
    except subprocess.TimeoutExpired:
        return ["Your audio took too long to check. Export it again and submit again."]
    finally:
        os.unlink(path)


def check_fields(p: Dict) -> List[str]:
    out = []
    missing = [label for k, label in REQUIRED if not p.get(k)]
    if missing:
        out.append(f"Please fill in: {', '.join(missing)}.")
    isrc = (p.get("isrc") or "").strip().upper()
    if isrc and not ISRC_RE.match(isrc):
        out.append(f"The ISRC \"{isrc}\" isn't valid. It looks like IN-ABC-24-00001 (country, registrant, year, number). Fix it or leave it blank.")
    try:
        rd = date.fromisoformat(str(p.get("release_date"))[:10])
        earliest = datetime.now(IST).date() + timedelta(days=MIN_DAYS)
        if rd < earliest:
            out.append(f"Your release date is {rd.strftime('%d %B %Y')}. Platforms need at least {MIN_DAYS} days, so choose {earliest.strftime('%d %B %Y')} or later and submit again.")
    except ValueError:
        out.append("Your release date isn't a valid date. Choose a date at least 7 days from today and submit again.")
    if not p.get("explicit_answered", True):
        out.append("Tell us whether the song has explicit lyrics.")
    return out


async def run(db, rid: str, get_object, now_iso, notify, art_max: int):
    doc = await db.free_service_requests.find_one({"id": rid}, {"_id": 0})
    p = doc.get("payload") or {}

    async def fetch(meta):
        if not meta or not meta.get("key"):
            return b"", ""
        data, _ = await asyncio.to_thread(get_object, meta["key"])
        return data, meta.get("name", "")

    art, art_name = await fetch(p.get("artwork"))
    aud, aud_name = await fetch(p.get("audio"))
    groups = {"Artwork": await asyncio.to_thread(check_artwork, art, art_name, art_max),
              "Audio": await asyncio.to_thread(check_audio, aud, aud_name), "Details": check_fields(p)}
    fails = [f"{k}: {m}" for k, v in groups.items() for m in v]
    now = now_iso()
    checks = {"state": "failed" if fails else "passed", "finished_at": now, "failures": fails, "started_at": (doc.get("checks") or {}).get("started_at")}
    if fails:
        sets = {"checks": checks, "dist_status": "needs_fixing", "fix_reason": " ".join(fails)}
        hist_status, note = "needs_fixing", "automated checks failed"
    else:
        sets = {"checks": checks, "dist_status": "under_review", "fix_reason": ""}
        hist_status, note = "under_review", "automated checks passed"
    hist = (doc.get("status_history") or []) + [{"status": hist_status, "at": now, "by": "Automated checks", "note": note}]
    await db.free_service_requests.update_one({"id": rid, "dist_status": "submitted"}, {"$set": {**sets, "status_history": hist, "updated_at": now}})
    if fails:
        await notify(doc["artist_id"], "distribution_needs_fixing", {"song": p.get("song_title", ""), "reason": " ".join(fails)})
