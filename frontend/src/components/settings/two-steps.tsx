"use client";

import { useState } from "react";
import { Button, Confirm, Field, Notice, Panel, Result } from "@/components/ui";
import { api, useAction, useMe } from "@/lib/api";

interface Start { secret: string; qr: string[] }

function Qr({ rows }: { rows: string[] }) {
  const n = rows.length + 8; // margen blanco de 4 módulos, que los lectores necesitan
  const d = rows.flatMap((r, y) => [...r].map((c, x) => (c === "1" ? `M${x + 4} ${y + 4}h1v1h-1z` : ""))).join("");
  return (
    <svg viewBox={`0 0 ${n} ${n}`} className="size-52 rounded-xl bg-white" role="img" aria-label="Código QR para tu aplicación de verificación" shapeRendering="crispEdges">
      <path d={d} fill="#000" />
    </svg>
  );
}

function CodeInput({ id, value, onChange, recovery }: { id: string; value: string; onChange: (v: string) => void; recovery?: boolean }) {
  return <input id={id} className="field" autoComplete="one-time-code" inputMode={recovery ? "text" : "numeric"} maxLength={recovery ? 20 : 6} required value={value} onChange={(e) => onChange(e.target.value.trim())} />;
}

export function TwoSteps() {
  const me = useMe();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<Start | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [off, setOff] = useState(false);
  const clear = () => { setPassword(""); setCode(""); };
  const start = useAction(() => api<Start>("/auth/two-steps/start", { method: "POST", body: { password } }), [], (r) => { setSetup(r); clear(); });
  const confirm = useAction(() => api<{ recovery_codes: string[] }>("/auth/two-steps/confirm", { method: "POST", body: { code } }), ["me"], (r) => { setCodes(r.recovery_codes); setSetup(null); clear(); });
  const disable = useAction(() => api("/auth/two-steps/disable", { method: "POST", body: { password, code } }), ["me"], () => { setOff(false); clear(); });

  return (
    <Panel title="Verificación en dos pasos">
      <Result of={me}>
        {(m) =>
          codes ? (
            <div className="space-y-3 text-sm">
              <Notice><strong>Activada.</strong> Guarda ahora estos códigos fuera del PC. No se vuelven a mostrar.</Notice>
              <p className="text-soft">Si pierdes el móvil, cada uno sirve una vez para entrar:</p>
              <ul className="figures grid select-all grid-cols-2 gap-2 rounded-sm bg-ground p-3 font-semibold">{codes.map((c) => <li key={c}>{c}</li>)}</ul>
              <Button variant="primary" onClick={() => setCodes(null)}>Ya los he guardado</Button>
            </div>
          ) : m.two_steps ? (
            <div className="space-y-3 text-sm">
              <p className="text-soft"><strong className="text-up">Activada.</strong> Al entrar se pide también el código de tu móvil. Te quedan {m.recovery_left} códigos de recuperación.</p>
              {m.recovery_left < 3 && <Notice kind="warning">Te quedan pocos códigos de recuperación. Para tener otros, desactívala y vuelve a activarla.</Notice>}
              <Button onClick={() => setOff(true)}>Desactivar</Button>
              <Confirm open={off} title="Desactivar la verificación en dos pasos" action="Desactivar" busy={disable.isPending} error={disable.error?.message} onConfirm={() => disable.mutate(undefined)} onClose={() => { setOff(false); clear(); disable.reset(); }}>
                <Field label="Contraseña">{(id) => <input id={id} type="password" className="field" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>
                <Field label="Código" hint="El de tu móvil o uno de recuperación">{(id) => <CodeInput id={id} value={code} onChange={setCode} recovery />}</Field>
              </Confirm>
            </div>
          ) : setup ? (
            <form className="space-y-4 text-sm" onSubmit={(e) => { e.preventDefault(); confirm.mutate(undefined); }}>
              <p className="text-soft">En el móvil, abre Google Authenticator, Microsoft Authenticator u otra parecida, pulsa «añadir» y escanea esto:</p>
              <Qr rows={setup.qr} />
              <p className="text-xs text-faint">Si no puedes escanearlo, escribe esta clave: <code className="select-all break-all text-soft">{setup.secret}</code></p>
              <Field label="Código de 6 cifras que aparece en el móvil">{(id) => <CodeInput id={id} value={code} onChange={setCode} />}</Field>
              {confirm.error && <Notice kind="error">{confirm.error.message}</Notice>}
              <div className="flex gap-2">
                <Button type="submit" variant="primary" busy={confirm.isPending} disabled={!/^\d{6}$/.test(code)}>Activar</Button>
                <Button variant="quiet" onClick={() => { setSetup(null); clear(); }}>Cancelar</Button>
              </div>
            </form>
          ) : (
            <form className="space-y-4 text-sm" onSubmit={(e) => { e.preventDefault(); start.mutate(undefined); }}>
              <p className="text-soft">Opcional. Aunque alguien sepa tu contraseña, no podrá entrar sin tu móvil. Será obligatoria si algún día se opera con dinero real.</p>
              <Field label="Tu contraseña">{(id) => <input id={id} type="password" className="field" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>
              {start.error && <Notice kind="error">{start.error.message}</Notice>}
              <Button type="submit" busy={start.isPending}>Empezar</Button>
            </form>
          )
        }
      </Result>
    </Panel>
  );
}
