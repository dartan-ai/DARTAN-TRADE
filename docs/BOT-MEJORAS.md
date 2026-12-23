# Mejoras del bot: protocolo y resultados

## Protocolo, escrito antes de ver ningún resultado (23/12/2026)

**Objetivo.** Saber si algún cambio mejora de verdad el [bot](BOT.md) después de comisiones. No se persigue ninguna cifra: si nada pasa, el bot se queda como está.

**Datos.** Velas diarias de Binance de 618 pares contra USDT, incluidos los retirados (LUNA, FTT y otros). Si una serie se interrumpe más de 3 días, se cierra en el último precio y lo que venga después cuenta como otra moneda.

- **Grupo de selección:** las 12 criptomonedas del bot, del 01/01/2020 al 22/12/2025.
- **Grupo de confirmación:** cada mes, las 30 con más volumen en los 90 días anteriores, sin las 12 del bot ni monedas estables, apalancadas, fiduciarias, oro o envueltas. Mismas fechas. El bot nunca las ha usado, y la lista se hace solo con lo que se sabía cada mes.
- **Último año (23/12/2025 a 22/12/2026):** ya se consultó con la versión actual. Se informa de él, pero no decide nada.

**Cambios que se prueban, uno a uno contra el bot actual.** No se añadirá ninguno después de ver los resultados.

| | Cambio |
|---|---|
| V1 | Fijar el límite de pérdida y el tamaño con el ATR de 14 días, sin IA. Sirve para saber si la IA aporta algo |
| V2 | Una IA (gradient boosting) ordena las candidatas según el rendimiento que espera a 28 días |
| V3 | La misma IA veta las compras cuya ganancia esperada no cubre las comisiones |
| V4 | La misma IA reduce hasta la mitad el riesgo de las compras que ve peores. Nunca lo sube |
| V5 | El límite de pérdida sube con el precio y nunca baja |
| V6 | El total invertido baja cuando la IA prevé que Bitcoin se moverá más de lo normal |
| V7 | Solo compra si más de la mitad de las criptomonedas están sobre su media de 100 días |
| V8 | Compra y vende con órdenes límite (0,40 % en vez de 0,80 %). Si el precio no baja un 0,2 % por debajo de la orden ese día, opera al cierre pagando el 0,80 %. El límite de pérdida siempre paga 0,80 % |

La IA aprende cada 90 días, solo con resultados ya terminados, de todas las monedas con volumen suficiente en cada momento.

**Regla para aceptar un cambio.** Medida: ratio de Sharpe diario, con 200 de presupuesto, comisiones, spread y deslizamiento. Se compara con el bot actual mezclando a la vez los mismos bloques de 30 días de ambos, 5.000 veces.

1. Pasa la selección si mejora en al menos el 80 % de las mezclas y su peor bajada no empeora más de 2 puntos.
2. Se acepta si en el grupo de confirmación mejora en al menos el 95 % de las mezclas. Si pasan varios, el listón sube a 1 − 5 % / número de cambios que llegan ahí.
3. Si se aceptan varios, se miden juntos una sola vez en los dos grupos.

**La pregunta «¿es capaz de ganar dinero?»** se responde con dos cifras: en qué parte de los periodos de 12 meses acaba ganando, y en qué parte de las mezclas acaba ganando.
