import type { Metadata } from "next";
import { Pending } from "@/components/pending";

export const metadata: Metadata = { title: "Strategies" };

export default function Page() {
  return (
    <Pending
      title="Strategies" phase={2}
      summary="Reglas de entrada y salida configurables que podrás activar, desactivar y comparar."
      will={["Trend Following", "EMA Crossover", "RSI Reversal", "Breakout Trading", "Momentum Trading", "Bollinger Bands Reversion"]}
      rules={["Ninguna estrategia se activa sin pasar por el motor de riesgo", "Ninguna se presenta como rentable sin pruebas estadísticas"]}
      today={{ text: "Las señales por confluencia ya combinan cruces, rupturas, momentum y temporalidades superiores.", href: "/signals", link: "Ver Trading Signals" }}
    />
  );
}
