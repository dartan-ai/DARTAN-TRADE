"use client";

import { useEffect, useState } from "react";
import { Toggle } from "@/components/ui";
import { canNotify, notify } from "@/lib/notify";
import { usePref } from "@/lib/prefs";

export function DesktopNotices() {
  const [on, setOn] = usePref("desktop", false);
  const [state, setState] = useState<"unsupported" | NotificationPermission>("default");
  useEffect(() => setState(canNotify() ? Notification.permission : "unsupported"), []);
  const flip = async (v: boolean) => {
    if (!v) return setOn(false);
    const p = await Notification.requestPermission();
    setState(p);
    setOn(p === "granted");
    if (p === "granted") notify(0, "DARTAN TRADE", "Así te llegarán los avisos.");
  };
  return (
    <div className="text-sm">
      <div className="flex items-center justify-between gap-3">
        <span>Mostrar también en este PC</span>
        <Toggle label="Mostrar avisos en este PC" checked={on && state === "granted"} disabled={state === "unsupported" || state === "denied"} onChange={flip} />
      </div>
      <p className="mt-1 text-xs text-faint">
        {state === "unsupported" ? "Este navegador no lo permite. Ábrela en el PC, en localhost, o conecta Telegram." : state === "denied" ? "El navegador lo tiene bloqueado. Permite las notificaciones de esta página en el candado de la dirección." : "Aparecen en una esquina de la pantalla mientras la aplicación esté abierta en una pestaña."}
      </p>
    </div>
  );
}
