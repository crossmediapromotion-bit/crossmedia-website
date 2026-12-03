import { useEffect } from "react";
import api from "@/lib/api";

let cache = null;
const load = () => (cache ||= api.get("/page-titles").then(r => r.data.titles).catch(() => { cache = null; return null; }));

export function usePageTitle(page) {
  useEffect(() => {
    let live = true;
    load().then(t => { if (live && t?.[page]) { document.title = t[page]; } });
    return () => { live = false; };
  }, [page]);
}
