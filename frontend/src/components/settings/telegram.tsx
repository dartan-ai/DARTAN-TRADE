"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Button, cx, Field, Loading, Notice, Panel, Result } from "@/components/ui";
import { api, useAction, useStatus } from "@/lib/api";
import type { Status } from "@/lib/types";

const TEST = { sent: "Mensaje enviado. Compruébalo en Telegram.", failed: "Telegram no ha aceptado el envío. Desconéctalo y vuelve a conectarlo.", not_configured: "Telegram no está conectado." };
interface Link { bot: string; url: string; code: string }

function Connected({ s }: { s: Status }) {
  const test = useAction(() => api<{ status: keyof typeof TEST }>("/alerts/telegram/test", { method: "POST" }), []);
  const forget = useAction(() => api("/alerts/telegram", { method: "DELETE" }), ["status"]);
  return (
    <div className="space-y-3 text-sm">
      <p className="text-soft">{s.telegram ? <>Conectado con <strong className="text-ink">{s.telegram.chat}</strong> por medio de @{s.telegram.bot}.</> : "Conectado con los datos del archivo .env."} En <a href="/alerts" className="text-info hover:underline">Avisos</a> eliges cuáles te llegan.</p>
      <div className="flex flex-wrap gap-2">
        <Button busy={test.isPending} onClick={() => test.mutate(undefined)}>Enviar prueba</Button>
        {s.telegram && <Button variant="quiet" busy={forget.isPending} onClick={() => forget.mutate(undefined)}>Desconectar</Button>}
      </div>
      {test.data && <p className={cx("text-xs", test.data.status === "sent" ? "text-up" : "text-down")}>{TEST[test.data.status]}</p>}
      {(test.error ?? forget.error) && <Notice kind="error">{(test.error ?? forget.error)!.message}</Notice>}
    </div>
  );
}

function Waiting({ link, onBack }: { link: Link; onBack: () => void }) {
  const [url] = useState(link.url);
  const found = useQuery({
    queryKey: ["telegram-detect", link.code], retry: false, gcTime: 0,
    queryFn: () => api<{ connected: boolean }>("/alerts/telegram/detect", { method: "POST" }),
    refetchInterval: (q) => (q.state.error || q.state.data?.connected ? false : 3000),
  });
  const done = useAction(async () => undefined, ["status", "rules"]);
  const { mutate } = done;
  useEffect(() => {
    if (found.data?.connected) mutate(undefined);
  }, [found.data, mutate]);
  return (
    <div className="space-y-3 text-sm">
      <p><strong>Paso 2 de 2.</strong> Abre tu bot en Telegram y pulsa <strong>Iniciar</strong>.</p>
      <a href={url} target="_blank" rel="noopener noreferrer" className="inline-flex h-10 items-center rounded-sm bg-brand px-4 font-semibold text-on-brand hover:bg-brand-hover pointer-coarse:h-12">Abrir @{link.bot}</a>
      <p className="text-soft">Si lo abres en otro dispositivo, envíale este mensaje: <code className="select-all rounded-sm bg-ground px-1.5 py-0.5">{link.code}</code></p>
      {found.error ? <Notice kind="error">{found.error.message}</Notice> : <Loading label="Esperando tu mensaje" />}
      <Button variant="quiet" onClick={onBack}>Usar otro token</Button>
    </div>
  );
}

export function Telegram() {
  const status = useStatus();
  const [token, setToken] = useState("");
  const [link, setLink] = useState<Link | null>(null);
  const connect = useAction(() => api<Link>("/alerts/telegram/connect", { method: "POST", body: { token } }), [], (r) => { setLink(r); setToken(""); });
  return (
    <Panel title="Avisos en tu móvil con Telegram">
      <Result of={status}>
        {(s) =>
          s.telegram_configured && (s.telegram || !link) ? <Connected s={s} /> : link ? <Waiting key={link.code} link={link} onBack={() => setLink(null)} /> : (
            <form className="space-y-4 text-sm" onSubmit={(e) => { e.preventDefault(); connect.mutate(undefined); }}>
              <p className="text-soft">Recibe los avisos aunque no tengas la aplicación abierta. Se hace una sola vez y es gratis.</p>
              <div>
                <p className="font-medium">Paso 1 de 2. Crea tu bot de avisos:</p>
                <ol className="mt-1.5 list-decimal space-y-1 pl-5 text-soft">
                  <li>Abre <a href="https://t.me/BotFather" target="_blank" rel="noopener noreferrer" className="text-info hover:underline">@BotFather</a> en Telegram y envíale <code>/newbot</code>.</li>
                  <li>Ponle un nombre y un usuario que acabe en «bot».</li>
                  <li>Copia el token que te da y pégalo aquí.</li>
                </ol>
              </div>
              <Field label="Token del bot" hint="Se guarda cifrado en tu PC y no se vuelve a mostrar.">
                {(id) => <input id={id} type="password" className="field" autoComplete="off" required value={token} onChange={(e) => setToken(e.target.value)} />}
              </Field>
              {connect.error && <Notice kind="error">{connect.error.message}</Notice>}
              <Button type="submit" variant="primary" busy={connect.isPending}>Continuar</Button>
            </form>
          )
        }
      </Result>
    </Panel>
  );
}
