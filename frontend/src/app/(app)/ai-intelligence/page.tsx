import type { Metadata } from "next";
import { Pending } from "@/components/pending";

export const metadata: Metadata = { title: "AI Intelligence" };

export default function Page() {
  return (
    <Pending
      title="AI Intelligence" phase={3}
      summary="Modelos estadísticos que clasifican el estado del mercado e indican cuánto se equivocan."
      will={["Clasificación de regímenes de mercado", "Detección de anomalías de precio y volumen", "Regresión logística, Random Forest y XGBoost comparados con una referencia simple", "Informes que explican cada resultado"]}
      rules={["Validación temporal, sin mezclar pasado y futuro", "Cada predicción muestra método, incertidumbre y límites", "Un modelo que no mejore la referencia simple no se publica"]}
      today={{ text: "La clasificación de tendencia actual usa reglas explícitas, no aprendizaje automático, y muestra cada criterio.", href: "/technical-analysis", link: "Ver Technical Analysis" }}
    />
  );
}
