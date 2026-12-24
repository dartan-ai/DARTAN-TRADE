# Bot a la baja: protocolo, resultados y límites

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

La persona pide por segunda vez que los bots sepan operar también cuando el mercado cae. El [tercer estudio](BOT-MEJORAS.md) ya midió añadir apuestas a la baja al bot de siempre y no se aceptó. Aquí se hace como un bot aparte, apagado al principio, con sus propios 200 ficticios. La persona decide si lo enciende, con el resultado a la vista.

## Protocolo, escrito antes de medir (23/12/2026)

**Reglas:** el espejo de las de siempre, las mismas del tercer estudio. Abre con 3 de 4 condiciones de bajada si Bitcoin cumple al menos 2, y cierra con 1 o ninguna. Solo apuesta a la baja. Mismos topes, riesgo, recorte y límite de pérdida, que ahora está por encima del precio. No se probará ninguna otra regla.

**Costes:** los de un contrato perpetuo, igual que el [apalancado](BOT-APALANCADO.md): 0,05 % sobre lo movido al abrir y al cerrar, spread y deslizamiento, un 0,5 % peor si salta el límite de pérdida, y liquidación al 5 % de lo movido. La financiación es la real de cada día: quien apuesta a la baja la cobra cuando es positiva y la paga cuando es negativa.

**Se mide:** x1, x2, x3, x5 y x10, abriendo al cierre del día y en cualquier minuto, con los mismos dos grupos de monedas, de 2020 a 2025, y el último año aparte.

**Decisiones fijadas de antemano:**

- Empieza apagado y en x1, pase lo que pase.
- Abre al cierre del día, salvo que hacerlo en cualquier minuto acabe, a x1, con al menos el mismo dinero y sin una bajada mayor en más de 5 puntos en los dos grupos.
- La aplicación enseña el resultado sea cual sea.

El último año ya se vio en el tercer estudio: casi todo cayó y es el escenario más favorable.

## Resultados

De 200, abriendo al cierre del día y a x1. Entre paréntesis, la peor bajada.

| | Las 12 del bot | Las que nunca había usado |
|---|---|---|
| 2020 a 2025 | 151 (36 %) | 187 (29 %) |
| Solo el último año | 230 (14 %) | 239 (9 %) |

En cualquier minuto fue peor: 111 y 165. A x10 lo pierde todo en las dos primeras semanas de 2020 en los dos grupos. **Una apuesta solo a la baja perdió en seis años y ganó en el último, cuando casi todo cayó.**

## Qué se hizo al final

Con esto medido, la persona aclaró lo que quería: un bot que se mueva desde ya y vaya cogiendo experiencia. Por eso no hay un bot solo a la baja. Las apuestas a la baja van dentro del [bot de prácticas](BOT-PRACTICAS.md).
