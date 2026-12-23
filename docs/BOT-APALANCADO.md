# Bot con apalancamiento: protocolo, resultados y límites

La persona pide un bot que use apalancamiento, con dinero ficticio. Será un segundo bot con su propio presupuesto, al lado del [primero](BOT.md), para poder compararlos.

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
