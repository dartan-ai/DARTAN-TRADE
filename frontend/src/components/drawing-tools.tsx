"use client";

import { Minus, Ruler, Slash, Trash2, Undo2 } from "lucide-react";
import type { Tool } from "@/lib/drawings";
import { cx } from "./ui";

const TOOLS = [
  { id: "level", label: "Marcar un precio", icon: Minus },
  { id: "line", label: "Dibujar una línea", icon: Slash },
  { id: "measure", label: "Medir", icon: Ruler },
] as const;
const btn = "grid size-9 place-items-center text-soft hover:bg-raised hover:text-ink disabled:opacity-40 pointer-coarse:size-11";

export function DrawingTools({ tool, count, onTool, onUndo, onClear }: { tool: Tool | null; count: number; onTool: (t: Tool | null) => void; onUndo: () => void; onClear: () => void }) {
  return (
    <div role="group" aria-label="Dibujar en el gráfico" className="flex overflow-hidden rounded-sm border border-line">
      {TOOLS.map((t) => (
        <button key={t.id} type="button" title={t.label} aria-label={t.label} aria-pressed={tool === t.id} onClick={() => onTool(tool === t.id ? null : t.id)} className={cx(btn, tool === t.id && "bg-raised text-brand!")}>
          <t.icon className="size-4" aria-hidden />
        </button>
      ))}
      <button type="button" title="Quitar el último dibujo" aria-label="Quitar el último dibujo" disabled={!count} onClick={onUndo} className={btn}><Undo2 className="size-4" aria-hidden /></button>
      <button type="button" title="Borrar todos los dibujos" aria-label="Borrar todos los dibujos" disabled={!count} onClick={onClear} className={btn}><Trash2 className="size-4" aria-hidden /></button>
    </div>
  );
}

export const HINTS: Record<Tool, string> = {
  level: "Pulsa en el gráfico el precio que quieres marcar.",
  line: "Pulsa el principio y el final de la línea.",
  measure: "Pulsa dos puntos para ver cuánto cambió el precio y en cuánto tiempo.",
};
