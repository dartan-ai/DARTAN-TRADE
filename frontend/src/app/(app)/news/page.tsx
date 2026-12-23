import type { Metadata } from "next";
import { Pending } from "@/components/pending";

export const metadata: Metadata = { title: "News & Sentiment" };

export default function Page() {
  return (
    <Pending
      title="News & Sentiment" phase={3}
      summary="Noticias de cripto, macroeconomía y regulación, con su sentimiento."
      will={["Fuentes con acceso autorizado: medios, reguladores y bancos centrales", "Sentimiento positivo, negativo o neutral", "Avisos de eventos que puedan mover la volatilidad"]}
      rules={["Cada noticia lleva fuente, fecha y enlace original", "Una noticia antigua nunca aparece como actual"]}
      today={{ text: "No hay ninguna fuente de noticias conectada. Las alertas de volumen y volatilidad avisan de movimientos anómalos en el precio.", href: "/alerts", link: "Configurar alertas" }}
    />
  );
}
