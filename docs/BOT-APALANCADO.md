# Bot con apalancamiento: protocolo, resultados y límites

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

La persona pide un bot que use apalancamiento, con dinero ficticio. Será un segundo bot con su propio presupuesto, al lado del [primero](BOT.md), para poder compararlos.

> **Desde el 24/12/2026 apuesta también a la baja.** Reglas y cifras nuevas en [BOT-DOS-SENTIDOS.md](BOT-DOS-SENTIDOS.md). Las de aquí son solo al alza.

## Protocolo, escrito antes de medir (23/12/2026)

**Qué significa «x3».** El bot decide lo mismo que el primero y con el mismo límite de pérdida, pero cada compra mueve 3 veces más dinero. También se multiplican por 3 el riesgo por operación, los topes por moneda y en total, y el punto en que recorta. El tope de pérdida diaria no se multiplica.

**Niveles:** x1, x2, x3, x5 y x10. No se probarán otros.

**Costes, los de un contrato perpetuo de Kraken:**

- 0,05 % sobre todo el dinero movido, al abrir y al cerrar, más spread y deslizamiento. Si salta el límite de pérdida, un 0,5 % peor.
- Financiación diaria real de Binance para las 12 monedas del bot. Para las demás, y donde falte el dato, la mediana de las 12 ese día.
- Liquidación: si en el peor momento del día lo que queda en la cuenta baja del 5 % del dinero movido (el margen de mantenimiento de Kraken en su nivel x10), se da todo por perdido y no vuelve a empezar.

**Datos:** los mismos dos grupos, de 2020 a 2025, y el último año aparte.

**Qué se mide:** dinero final, peor bajada, peor día, liquidaciones y, mezclando bloques de 30 días 5.000 veces, en cuántos años simulados la cuenta acaba perdiendo, llega a perder la mitad y llega a perder el 90 %.

**Nivel inicial:** el más alto, a partir de x2, en el que la probabilidad de llegar a perder la mitad en un año no pase del 5 % en ninguno de los dos grupos. Si ninguno lo cumple, se empieza en x2, el más bajo, y se dice claramente. La persona podrá cambiarlo viendo estos datos.

## Resultados

Con 200 de inicio, de 2020 a 2025, comprando en cualquier minuto (la forma con la que empieza este bot, ver [BOT-MINUTO](BOT-MINUTO.md)). «Años» son los simulados con bloques de 30 días.

**Con sus 12 monedas, minuto a minuto**

| | Acaba con | Peor bajada | Peor día | Años que pierde | Años que llega a perder la mitad | Solo el último año |
|---|---|---|---|---|---|---|
| x2 | 5.609 | 54 % | −24 % | 19 % | 1 % | 194 |
| x3 | 11.314 | 68 % | −32 % | 20 % | 5 % | 191 |
| x5 | 28.331 | 76 % | −32 % | 21 % | 13 % | 188 |
| x10 | 39.254 | 90 % | −42 % | 28 % | 34 % | 208 |

**Con monedas que nunca había usado, hora a hora**

| | Acaba con | Peor bajada | Peor día | Años que pierde | Años que llega a perder la mitad | Solo el último año |
|---|---|---|---|---|---|---|
| x2 | 329 | 84 % | −43 % | 44 % | 14 % | 230 |
| x3 | 320 | 91 % | −47 % | 46 % | 25 % | 242 |
| x5 | 232 | 96 % | −52 % | 49 % | 42 % | 265 |
| x10 | 40 | 99 % | −57 % | 60 % | 56 % | 53 |

La primera medición, con velas diarias, dio lo mismo en lo importante: ningún nivel desde x2 cumple la regla en los dos grupos. En las monedas nuevas, la probabilidad de llegar a perder la mitad fue del 10,9 % a x2, 19,7 % a x3, 33,4 % a x5 y 54,4 % a x10.

**Nivel inicial: x2, porque ninguno pasó.** No es un nivel seguro; es el más bajo.

**Liquidaciones.** Comprando al minuto no hubo ninguna: saltaron antes los límites de pérdida. Comprando solo al cierre, x10 con las monedas nuevas fue liquidado a los cuatro años y lo perdió todo.

**No hace que acierte más.** El Sharpe baja al subir el apalancamiento en los dos grupos: con velas diarias, de 1,08 a 0,69 y de 0,23 a −0,19 entre x1 y x10.

## Cómo es en la aplicación

- Lleva sus propias cuentas (tablas `leverage_bots` y `leverage_trades`). No toca la cuenta de práctica ni el otro bot, y nada puede llegar a un exchange.
- Compra y vende contra el libro de órdenes real del mercado al contado, con 0,05 % de comisión sobre lo movido y deslizamiento.
- Financiación fija del 0,03 % diario, la media de las 12 monedas de 2020 a 2025, cobrada por tiempo transcurrido. La real cambia cada día y en 2021 fue mucho más alta.
- Cada 2 segundos comprueba los límites de pérdida y la liquidación. Al liquidarse, el dinero queda en cero, nunca en negativo, y hay que pulsar «Empezar de nuevo». Los intentos anteriores se conservan.

## Límites de estas cifras

- Las 12 monedas son grandes hoy porque subieron. A x2 pasó de 200 a 2.924 solo en 2020 y 2021; en los cuatro años siguientes ni siquiera se dobló. Fíate más del segundo grupo.
- La hora no ve los picos dentro de la hora, y en una caída brusca el precio real de salida puede ser peor que el 0,5 % supuesto.
- Kraken no ofrece cualquier moneda ni cualquier nivel a un minorista europeo. No se ha comprobado cuáles podría usar esta persona.
- El margen de mantenimiento real sube con los niveles bajos, así que a x2 o x3 una cuenta real podría liquidarse antes que aquí.
- La previsión de la IA se midió con toda la historia de cada moneda, y en la aplicación solo recibe 720 velas diarias de Kraken.
- No está demostrado que gane dinero.
