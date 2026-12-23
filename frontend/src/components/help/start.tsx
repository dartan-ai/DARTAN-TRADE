"use client";

import { CircleCheck, Circle } from "lucide-react";
import Link from "next/link";
import { useAccount, useBacktests, useTrades } from "@/lib/api";
import { usePref } from "@/lib/prefs";
import { Button, cx, Panel } from "../ui";

/** Los tres primeros pasos. Se marcan solos con lo que ya hay en la cuenta; no se guarda nada aparte. */
function useSteps() {
  const account = useAccount();
  const trades = useTrades();
  const tests = useBacktests();
  if (!account.data || !trades.data || !tests.data) return null;
  const sold = trades.data.trades.some((t) => !t.strategy);
  return [
    { done: sold || account.data.positions.some((p) => !p.strategy), href: "/paper-trading", title: "Haz una compra de práctica", text: "Elige BTC, pulsa «Rellenar los dos precios por mí» y después «Comprar en simulación»." },
    { done: sold, href: "/portfolio", title: "Véndela y mira el resultado", text: "Pulsa «Cerrar» en tu posición. En Historial verás si ganaste, con las comisiones ya restadas." },
    { done: tests.data.some((r) => r.status === "done"), href: "/backtesting", title: "Prueba una estrategia con el pasado", text: "Pulsa el botón y lee la conclusión. Así sabrás si habría ganado o perdido." },
  ];
}

function Steps({ steps }: { steps: NonNullable<ReturnType<typeof useSteps>> }) {
  const next = steps.findIndex((s) => !s.done);
  return (
    <ol className="grid gap-3 md:grid-cols-3">
      {steps.map((s, i) => (
        <li key={s.href}>
          <Link href={s.href} className={cx("flex h-full gap-3 rounded-xl border p-4 transition-colors hover:bg-raised", i === next ? "border-brand" : "border-line")}>
            {s.done ? <CircleCheck className="mt-0.5 size-5 shrink-0 text-up" aria-label="Hecho" /> : <Circle className={cx("mt-0.5 size-5 shrink-0", i === next ? "text-brand" : "text-faint")} aria-label="Pendiente" />}
            <span>
              <span className="block font-semibold">{i + 1}. {s.title}</span>
              <span className="mt-1 block text-sm text-soft">{s.text}</span>
            </span>
          </Link>
        </li>
      ))}
    </ol>
  );
}

/** En Inicio: desaparece al terminar los pasos o al ocultarla. */
export function StartCard() {
  const steps = useSteps();
  const [hidden, setHidden] = usePref("start-hidden", false);
  if (!steps || hidden || steps.every((s) => s.done)) return null;
  return (
    <Panel title="Empieza por aquí" aside={<Button small variant="quiet" onClick={() => setHidden(true)}>Ocultar</Button>}>
      <Steps steps={steps} />
      <p className="mt-4 text-sm text-soft">Todo es con dinero ficticio. Si no entiendes algo, pulsa <strong className="font-semibold text-ink">Ayuda</strong> arriba, en cualquier pantalla.</p>
    </Panel>
  );
}

export function StartSteps() {
  const steps = useSteps();
  return steps && <Panel title="Tus tres primeros pasos"><Steps steps={steps} /></Panel>;
}
