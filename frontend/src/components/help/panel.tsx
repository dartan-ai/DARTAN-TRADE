"use client";

import { CircleHelp, X } from "lucide-react";
import Link from "next/link";
import { useRef } from "react";
import { helpFor } from "@/lib/help/screens";
import { Notice } from "../ui";
import { Terms } from "./terms";

/** Ayuda de la pantalla abierta, en un panel lateral que no saca de lo que se está haciendo. */
export function HelpButton({ path }: { path: string }) {
  const ref = useRef<HTMLDialogElement>(null);
  const h = helpFor(path);
  if (!h) return null;
  return (
    <>
      <button type="button" onClick={() => ref.current?.showModal()} className="flex h-9 items-center gap-1.5 rounded-full border border-line px-3 font-medium text-ink hover:bg-raised pointer-coarse:h-11">
        <CircleHelp className="size-4 text-brand" aria-hidden />
        Ayuda
      </button>
      <dialog
        ref={ref} aria-label={`Ayuda de ${h.name}`}
        onClick={(e) => e.target === e.currentTarget && e.currentTarget.close()}
        className="fixed inset-y-0 left-auto right-0 m-0 h-dvh max-h-none w-[min(100vw,28rem)] max-w-none border-l border-line bg-panel p-0 text-ink backdrop:bg-black/70"
      >
        <div className="flex h-full flex-col pt-[env(safe-area-inset-top,0px)]">
          <div className="flex min-h-14 shrink-0 items-center justify-between border-b border-line pl-5 pr-2">
            <h2 className="text-lg font-semibold">{h.name}</h2>
            <button type="button" aria-label="Cerrar ayuda" className="grid size-11 place-items-center rounded-full text-soft hover:bg-raised hover:text-ink" onClick={() => ref.current?.close()}>
              <X className="size-5" aria-hidden />
            </button>
          </div>
          <div className="flex-1 space-y-6 overflow-y-auto overscroll-contain p-5 pb-[calc(1.25rem+env(safe-area-inset-bottom,0px))]">
            <p>{h.what}</p>
            <section>
              <h3 className="mb-2 font-semibold">Qué hacer aquí</h3>
              <ol className="list-decimal space-y-2 pl-5 text-sm text-soft marker:font-semibold marker:text-ink">
                {h.steps.map((s) => <li key={s} className="pl-1">{s}</li>)}
              </ol>
            </section>
            {h.careful && <Notice kind="warning">{h.careful}</Notice>}
            <section>
              <h3 className="mb-1 font-semibold">Qué significa cada cosa</h3>
              <Terms ids={h.terms} />
            </section>
            <Link href="/help" className="inline-flex min-h-11 items-center text-sm text-info hover:underline">Ver la guía completa y el diccionario</Link>
          </div>
        </div>
      </dialog>
    </>
  );
}
