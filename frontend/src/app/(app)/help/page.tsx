"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useState } from "react";
import { StartSteps } from "@/components/help/start";
import { Terms } from "@/components/help/terms";
import { Empty, Page, Panel } from "@/components/ui";
import { GROUPS, searchTerms } from "@/lib/help/glossary";

const To = ({ href, children }: { href: string; children: ReactNode }) => <Link href={href} className="text-info hover:underline">{children}</Link>;

const DAILY: ReactNode[] = [
  <>Abre <To href="/">Inicio</To> y mira cuánto tienes y si algo que compraste se ha vendido solo.</>,
  <>Mira <To href="/alerts">Avisos</To> por si ha pasado algo importante.</>,
  <>Si quieres practicar, haz una compra con límite de pérdida. Si nada te convence, no hagas nada.</>,
  <>Una vez por semana, abre <To href="/history">Historial</To> y mira si ganas o pierdes después de comisiones.</>,
];

const QUESTIONS: [string, ReactNode][] = [
  ["¿Puedo ganar 500 al día con esto?", <>
    <p>No cuentes con ello. Con 10.000 invertidos, 500 al día es un 5 % diario. Quien lo lograra todos los días tendría más de 40.000 al cabo de un mes. Nada de lo que se ha probado en esta aplicación se acerca a eso.</p>
    <p>Además, para buscar mucha ganancia rápida hay que arriesgar mucho, y así es como se pierde casi todo en unos días.</p>
  </>],
  ["¿Hay alguna operación que gane seguro?", <p>No. Ni una persona, ni un bot, ni una IA saben lo que hará el precio. Lo que sí se puede decidir es cuánto pierdes cuando te equivocas, y para eso está el límite de pérdida.</p>],
  ["¿Puedo perder dinero de verdad aquí?", <p>No. Todo es dinero ficticio y la aplicación no está conectada a ninguna cuenta tuya. Los precios sí son reales, salvo que arriba ponga «Precios simulados».</p>],
  ["¿Cómo se opera con más seguridad?", <ul className="list-disc space-y-1 pl-5">
    <li>Pon siempre un límite de pérdida antes de comprar.</li>
    <li>Arriesga muy poco en cada compra. La cuenta viene con un 0,5 %.</li>
    <li>Opera poco: cada compra y cada venta pagan comisión.</li>
    <li>No subas la cantidad para recuperar lo que has perdido.</li>
    <li>No uses nunca dinero que necesites ni dinero prestado.</li>
  </ul>],
  ["¿Cuándo tiene sentido usar dinero real?", <p>Solo si, después de 30 operaciones o más, ganas con las comisiones restadas y mejoras a «Comprar y mantener». Hasta el 23 de diciembre de 2026 ninguna estrategia de la aplicación lo ha demostrado, así que por ahora lo prudente es seguir practicando.</p>],
  ["¿Por qué no me deja comprar?", <p>Porque la compra se salta uno de tus límites, o porque hay un bloqueo por pérdidas. En <To href="/paper-trading">Practicar</To>, la línea con una ✕ dice cuál es.</p>],
  ["He comprado y ya pierdo, aunque el precio no se ha movido. ¿Por qué?", <p>Por la comisión y la diferencia entre el precio de compra y el de venta. Con la comisión que trae la cuenta, el precio tiene que subir más de un 1,6 % solo para no perder.</p>],
  ["¿Tengo que dejar el PC encendido?", <p>Sí. Los avisos, los límites de pérdida y las compras automáticas funcionan mientras el PC está encendido con la aplicación en marcha. Si se apaga, los límites de pérdida se revisan al volver y se vende al precio de ese momento, que puede ser peor.</p>],
];

function Dictionary() {
  const [text, setText] = useState("");
  const found = searchTerms(text);
  return (
    <Panel
      title="Diccionario"
      aside={
        <label className="relative block">
          <span className="sr-only">Buscar una palabra</span>
          <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2" aria-hidden />
          <input className="field pl-9!" placeholder="Buscar: stop, RSI…" value={text} onChange={(e) => setText(e.target.value)} />
        </label>
      }
    >
      {text.trim() ? (
        found.length ? <Terms ids={found} /> : <Empty>No está «{text.trim()}». Prueba con otra palabra.</Empty>
      ) : (
        <div className="grid items-start gap-x-10 gap-y-6 md:grid-cols-2 xl:grid-cols-3">
          {GROUPS.map((g) => (
            <section key={g.title}>
              <h3 className="mb-1 font-semibold">{g.title}</h3>
              <Terms ids={g.terms} />
            </section>
          ))}
        </div>
      )}
    </Panel>
  );
}

export default function HelpPage() {
  return (
    <Page title="Empieza aquí" intro="Compras algo, esperas a que cambie el precio y lo vendes. Si lo vendes más caro, ganas; si no, pierdes. Esta aplicación te deja practicar eso con precios reales y dinero ficticio.">
      <StartSteps />
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Panel title="Preguntas frecuentes">
          <ul>
            {QUESTIONS.map(([q, a]) => (
              <li key={q} className="border-b border-line/60 last:border-b-0">
                <details>
                  <summary className="min-h-11 content-center py-2 font-medium hover:text-info">{q}</summary>
                  <div className="max-w-[70ch] space-y-2 pb-4 pl-4 text-sm text-soft">{a}</div>
                </details>
              </li>
            ))}
          </ul>
        </Panel>
        <Panel title="Qué hacer cada día, en cinco minutos">
          <ol className="list-decimal space-y-2.5 pl-5 text-soft marker:font-semibold marker:text-ink">
            {DAILY.map((d, i) => <li key={i} className="pl-1">{d}</li>)}
          </ol>
        </Panel>
      </div>
      <Dictionary />
    </Page>
  );
}
