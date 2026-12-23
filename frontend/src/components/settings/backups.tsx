"use client";

import { Download } from "lucide-react";
import { Button, Notice, Panel, Result } from "@/components/ui";
import { api, useAction, useBackups } from "@/lib/api";
import { fullDateTime, num } from "@/lib/format";

export function Backups() {
  const backups = useBackups();
  const save = useAction(() => api("/backups", { method: "POST" }), ["backups"]);
  return (
    <Panel title="Copias de seguridad" aside={backups.data?.supported && <Button small busy={save.isPending} onClick={() => save.mutate(undefined)}>Guardar una ahora</Button>}>
      <Result of={backups}>
        {(b) =>
          !b.supported ? <p className="text-sm text-soft">Esta instalación usa PostgreSQL. La copia se hace con pg_dump, como explica el README.</p> : (
            <div className="space-y-3 text-sm">
              <p className="text-soft">Tu cuenta, tus operaciones y el bot se copian solos una vez al día. Se guardan las 14 últimas. Para volver a una, haz doble clic en <strong className="text-ink">restaurar.cmd</strong>, en la carpeta de Dartan Trade.</p>
              {(save.error?.message ?? b.error) && <Notice kind="error">{save.error?.message ?? `La última copia ha fallado: ${b.error}`}</Notice>}
              {b.items.length ? (
                <ul className="max-h-52 overflow-y-auto rounded-sm border border-line">
                  {b.items.map((i) => (
                    <li key={i.name} className="flex items-center justify-between gap-3 border-b border-line/60 py-1 pl-3 pr-1 last:border-b-0">
                      <span>{fullDateTime(i.created_at)} <span className="text-xs text-faint">{num(i.size / 1048576, 1)} MB</span></span>
                      <a href={`/api/backups/${i.name}`} download aria-label={`Descargar la copia del ${fullDateTime(i.created_at)}`} className="grid size-9 place-items-center rounded-sm text-soft hover:bg-raised hover:text-ink pointer-coarse:size-11"><Download className="size-4" aria-hidden /></a>
                    </li>
                  ))}
                </ul>
              ) : <p className="text-faint">Todavía no hay ninguna. La primera se guarda al minuto de arrancar.</p>}
              <p className="text-xs text-faint">Están en {b.folder}. Descarga alguna en otro sitio: si se estropea el disco, se perderían con él.</p>
            </div>
          )
        }
      </Result>
    </Panel>
  );
}
