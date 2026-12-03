import { useEffect, useState } from "react";
import api from "@/lib/api";
import { BackLink } from "@/components/nav/BackLink";
import { Bell } from "lucide-react";
export default function Notifications() {
  const [list, setList] = useState([]);
  useEffect(() => { api.get("/notifications").then(r => setList(r.data)); }, []);
  return (
    <div className="p-8 max-w-3xl">
      <BackLink to="/artist" label="Dashboard" />
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-6">Notifications</h1>
      <div className="space-y-2">
        {list.map(n => (
          <div key={n.id} className={`card p-5 flex gap-3 ${!n.read ? 'border-pink-200' : ''}`} data-testid={`notif-${n.id}`}>
            <div className="w-10 h-10 rounded-full bg-pink-50 flex items-center justify-center shrink-0"><Bell className="w-4 h-4 text-pink-600" /></div>
            <div className="flex-1"><div className="font-heading font-bold">{n.title}</div><div className="text-sm text-slate-500">{n.message}</div><div className="text-xs text-slate-400 mt-1">{new Date(n.created_at).toLocaleString()}</div></div>
          </div>
        ))}
        {list.length === 0 && <div className="card p-10 text-center text-slate-400">No notifications</div>}
      </div>
    </div>
  );
}
