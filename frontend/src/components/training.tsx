"use client";

import { cx, Panel, Result } from "@/components/ui";
import { useTraining } from "@/lib/api";
import { ago, day, pct } from "@/lib/format";
import type { TrainingRun } from "@/lib/types";

const VERDICT = {
  better: { text: "Mejora de forma clara", cls: "text-up" },
  worse: { text: "Empeora", cls: "text-down" },
  inconclusive: { text: "Sin diferencia clara", cls: "text-soft" },
  insufficient: { text: "Faltan datos", cls: "text-faint" },
};

function Run({ r, used }: { r: TrainingRun; used: number }) {
  return (
    <>
      <p className="text-lg font-semibold">{r.winner ? "Hay una forma de aprender que parece mejor" : "El bot sigue con su IA actual: nada la mejora con claridad"}</p>
      <p className="mt-1 max-w-[75ch] text-sm text-soft">
        {r.winner
          ? "No se cambia sola. Antes tiene que superar la prueba del bot, con comisiones y con criptomonedas que no ha usado."
          : "Se examinó con el último año, que ninguna forma de aprender había visto."}
      </p>
      <div className="mt-4 overflow-x-auto">
        <table className="figures w-full min-w-[30rem] text-sm">
          <thead><tr className="border-b border-line text-left text-xs text-faint"><th className="py-2 pr-3 font-medium">Cómo aprende</th><th className="py-2 pr-3 text-right font-medium">Error medio</th><th className="py-2 font-medium">Frente a la actual</th></tr></thead>
          <tbody>
            <tr className="border-b border-line/60"><td className="py-2.5 pr-3 font-medium">La actual: últimos {used} días</td><td className="py-2.5 pr-3 text-right">{pct(r.error, false, 1)}</td><td className="py-2.5 text-soft">En uso</td></tr>
            {r.candidates.map((c) => <tr key={c.key} className="border-b border-line/60 last:border-b-0"><td className="py-2.5 pr-3">{c.name}</td><td className="py-2.5 pr-3 text-right">{pct(c.error, false, 1)}</td><td className={cx("py-2.5", VERDICT[c.level].cls)}>{VERDICT[c.level].text}</td></tr>)}
          </tbody>
        </table>
      </div>
      <p className="mt-3 max-w-[85ch] text-xs text-faint">
        Repaso de {ago(r.at)} con {r.candles.toLocaleString("es-ES")} velas diarias de {r.assets} criptomonedas, desde el {day(r.from)}. El error es cuánto se equivoca al prever cuánto se moverá el precio en una semana; no prevé si subirá o bajará.
      </p>
    </>
  );
}

/** Repaso semanal de la IA del bot con todo el histórico. */
export function Training() {
  const training = useTraining();
  return (
    <Panel title="Entrenamiento de la IA del bot" aside="Aprende de nuevo cada día y se examina cada semana">
      <Result of={training}>
        {(d) => (d.runs[0] ? <Run r={d.runs[0]} used={d.used} /> : <p className="text-sm text-soft">{d.disabled ?? (d.running ? "Haciendo el primer repaso. La primera vez descarga el histórico y tarda unos minutos." : "El primer repaso empieza a los pocos minutos de abrir la aplicación.")}</p>)}
      </Result>
    </Panel>
  );
}
