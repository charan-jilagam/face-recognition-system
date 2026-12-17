import { Bell, BellRing } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api, errorMessage, get } from "@/lib/api";
import { disablePush, enablePush, pushSupported, syncPush } from "@/lib/push";
import { cn, formatDate, formatTime } from "@/lib/utils";
import { Dropdown, iconButton } from "./Chrome";

interface Note { id: number; at: string; title: string; body: string; url: string; read: boolean }

export function NotificationBell() {
  const [data, setData] = useState<{ unread: number; items: Note[] }>({ unread: 0, items: [] });
  const [push, setPush] = useState(false);
  const newest = useRef<number | null>(null);

  const load = useCallback(() => {
    get<{ unread: number; items: Note[] }>("/notifications").then((next) => {
      if (!next?.items) return;
      const top = next.items[0];
      // Pop up only what arrived while the app was open.
      if (top && newest.current !== null && top.id > newest.current) toast(top.title, { description: top.body });
      newest.current = top?.id ?? 0;
      setData(next);
    }).catch(() => {});
  }, []);

  useEffect(() => {
    load();
    syncPush().then(setPush).catch(() => {});
    const timer = setInterval(() => document.visibilityState === "visible" && load(), 20000);
    window.addEventListener("attendance-changed", load);
    return () => { clearInterval(timer); window.removeEventListener("attendance-changed", load); };
  }, [load]);

  const toggle = async () => {
    try {
      if (push) await disablePush();
      else await enablePush();
      setPush(!push);
      toast.success(push ? "Alerts turned off on this device" : "Alerts turned on for this device");
    } catch (e) {
      toast.error(e instanceof Error && !("isAxiosError" in e) ? e.message : errorMessage(e));
    }
  };

  const read = () => {
    if (!data.unread) return;
    api.post("/notifications/read").then(() => setData((d) => ({ unread: 0, items: d.items.map((n) => ({ ...n, read: true })) }))).catch(() => {});
  };

  const label = data.unread ? `Notifications, ${data.unread} unread` : "Notifications";
  return (
    <Dropdown label={label} triggerClass={cn(iconButton, "relative")} panelClass="fixed inset-x-3 top-16 sm:absolute sm:inset-x-auto sm:right-0 sm:top-[calc(100%+0.5rem)] sm:w-96"
      trigger={<>
        <Bell className="h-[18px] w-[18px]" />
        {data.unread > 0 && <span className="absolute -right-1 -top-1 grid h-5 min-w-5 place-items-center rounded-full bg-rose-600 px-1 text-[11px] font-bold text-white">{data.unread > 9 ? "9+" : data.unread}</span>}
      </>}>
      {(close) => (
        <div>
          <div className="flex items-center justify-between gap-3 px-3 py-2">
            <p className="font-bold text-navy">Notifications</p>
            {data.unread > 0 && <button className="text-sm font-semibold text-brand-600" onClick={read}>Mark all read</button>}
          </div>
          {data.items.length === 0 ? <p className="px-3 py-8 text-center text-sm text-slate-500">Nothing yet. Check-ins and leave updates appear here.</p> : (
            <ul className="max-h-[50dvh] divide-y divide-slate-100 overflow-y-auto">
              {data.items.map((n) => (
                <li key={n.id}>
                  <Link to={n.url} onClick={() => { read(); close(); }} className="flex gap-3 rounded-xl px-3 py-3 hover:bg-brand-50">
                    <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", n.read ? "bg-transparent" : "bg-brand-600")} />
                    <span className="min-w-0 text-sm">
                      <b className="block text-navy">{n.title}</b>
                      <span className="block break-words text-slate-600">{n.body}</span>
                      <span className="block text-xs text-slate-500">{formatDate(n.at.slice(0, 10))}, {formatTime(n.at)}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          <div className="border-t border-slate-100 px-3 pb-1 pt-3">
            {pushSupported() ? (
              <button onClick={toggle} className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 py-2.5 text-sm font-semibold text-navy hover:bg-brand-50">
                <BellRing className="h-4 w-4" />{push ? "Turn off alerts on this device" : "Turn on alerts on this device"}
              </button>
            ) : <p className="pb-2 text-xs text-slate-500">Alerts outside the app need HTTPS. On iPhone, first add this site to your Home Screen.</p>}
          </div>
        </div>
      )}
    </Dropdown>
  );
}
