import type { Metadata } from "next";
import { Pending } from "@/components/pending";

export const metadata: Metadata = { title: "Trading real" };

export default function Page() {
  return (
    <Pending
      title="Trading real" phase={4}
      summary="Deshabilitado. Esta versión no contiene código capaz de enviar órdenes a un exchange ni pide claves API."
      will={["Órdenes en Kraken con conciliación de saldos", "Claves API cifradas en el servidor", "Registro de auditoría de cada orden y ejecución"]}
      rules={["Autorización explícita y confirmación de la configuración", "Claves sin permiso de retirada: si lo tienen, se rechazan", "Límites de riesgo, saldo y conexión comprobados antes de cada orden", "Un periodo previo en la cuenta de práctica con la misma estrategia"]}
      today={{ text: "La cuenta de práctica usa el mismo motor de riesgo por el que pasarán las órdenes reales.", href: "/paper-trading", link: "Abrir la cuenta de práctica" }}
    />
  );
}
