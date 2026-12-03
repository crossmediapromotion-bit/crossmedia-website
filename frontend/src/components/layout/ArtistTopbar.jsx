import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bell } from "lucide-react";
import api from "@/lib/api";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

const CHIME_EVENTS = ["promo_request_creator", "draft_review_added_creator"];
function playChime() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [[880, 0], [1320, 0.16]].forEach(([f, t]) => {
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.frequency.value = f; o.type = "sine";
      g.gain.setValueAtTime(0.0001, ctx.currentTime + t);
      g.gain.exponentialRampToValueAtTime(0.25, ctx.currentTime + t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + t + 0.45);
      o.connect(g); g.connect(ctx.destination); o.start(ctx.currentTime + t); o.stop(ctx.currentTime + t + 0.5);
    });
  } catch { /* browser blocked audio */ }
}
function chimeForNew(list) {
  const done = new Set(JSON.parse(localStorage.getItem("cm_chimed") || "[]"));
  const fresh = list.filter(n => !n.read && CHIME_EVENTS.includes(n.event) && !done.has(n.id));
  if (!fresh.length) return;
  fresh.forEach(n => done.add(n.id));
  localStorage.setItem("cm_chimed", JSON.stringify([...done].slice(-200)));
  playChime();
}

export function NotificationBell({ sound = false, allTo = "/artist/notifications" }) {
  const [list, setList] = useState([]);
  const [open, setOpen] = useState(false);
  const nav = useNavigate();
  const load = () => api.get("/notifications").then(r => { setList(r.data || []); if (sound) chimeForNew(r.data || []); }).catch(() => {});
  useEffect(() => { load(); const t = setInterval(load, sound ? 30000 : 60000); return () => clearInterval(t); }, []); // eslint-disable-line
  const unread = list.filter(n => !n.read).length;
  const openOne = async (n) => {
    if (!n.read) { try { await api.post(`/notifications/${n.id}/read`); } catch {} }
    setOpen(false); load();
    if (n.link) nav(n.link);
  };
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button className="relative w-10 h-10 rounded-full bg-white border border-slate-200 flex items-center justify-center hover:border-pink-300 transition-colors" data-testid="topbar-notifications-btn" aria-label="Notifications">
          <Bell className="w-4 h-4 text-slate-600" />
          {unread > 0 && <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-pink-600 text-white text-[10px] font-bold flex items-center justify-center" data-testid="topbar-unread-count">{unread > 99 ? "99+" : unread}</span>}
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-0 bg-white" data-testid="notifications-popover">
        <div className="px-4 py-3 border-b border-slate-100 font-heading font-bold text-sm">Notifications</div>
        <div className="max-h-96 overflow-y-auto">
          {list.slice(0, 15).map(n => (
            <button key={n.id} onClick={() => openOne(n)} className={`w-full text-left px-4 py-3 border-b border-slate-50 hover:bg-slate-50 ${!n.read ? "bg-pink-50/40" : ""}`} data-testid={`topbar-notif-${n.id}`}>
              <div className="text-sm font-semibold text-slate-900 flex items-center gap-2">{!n.read && <span className="w-1.5 h-1.5 rounded-full bg-pink-600 shrink-0" />}{n.title}</div>
              <div className="text-xs text-slate-500 line-clamp-2">{n.message}</div>
              <div className="text-[10px] text-slate-400 mt-0.5">{new Date(n.created_at).toLocaleString()}</div>
            </button>
          ))}
          {list.length === 0 && <div className="px-4 py-8 text-center text-sm text-slate-400">No notifications</div>}
        </div>
        {allTo && <Link to={allTo} onClick={() => setOpen(false)} className="block text-center text-xs font-bold text-pink-600 py-2.5 hover:bg-slate-50" data-testid="topbar-notifications-all">See all notifications</Link>}
      </PopoverContent>
    </Popover>
  );
}

export default function ArtistTopbar() {
  return (
    <div className="flex justify-end items-center gap-2 px-4 md:px-8 pt-5" data-testid="artist-topbar">
      <NotificationBell />
    </div>
  );
}
