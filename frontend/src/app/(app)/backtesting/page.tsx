import type { Metadata } from "next";
import { Pending } from "@/components/pending";

export const metadata: Metadata = { title: "Backtesting" };

export default function Page() {
  return (
    <Pending
      title="Backtesting" phase={2}
      summary="Comprobar una estrategia con datos históricos antes de confiar en ella."
      will={["Motor vela a vela con comisiones, spread y deslizamiento", "Rentabilidad, Sharpe, Sortino, drawdown, profit factor y esperanza", "Pruebas fuera de muestra y walk-forward", "Comparación de estrategias y exportación de informes"]}
      rules={["Las decisiones solo usan velas ya cerradas", "Cada resultado indica cuántas variantes se probaron", "Un resultado pasado no se presenta como garantía"]}
      today={{ text: "Paper Trading aplica ya el mismo modelo de costes que usará el backtesting.", href: "/paper-trading", link: "Abrir Paper Trading" }}
    />
  );
}
