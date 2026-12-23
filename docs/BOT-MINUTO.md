# Bot que mira el mercado cada minuto: protocolo y resultados

La persona pide que el bot revise el mercado cada minuto y no una vez al día. Mirarlo cada minuto y enseñarlo en vivo no cuesta nada. Lo que hay que medir es si conviene **comprar y vender** en cualquier minuto.

## Protocolo, escrito antes de medir (23/12/2026)

Las reglas no cambian: las mismas cuatro condiciones, los mismos importes y los mismos límites. Lo único que cambia es cuándo se leen. En cada minuto se calcula la vela del día tal como va hasta ese momento, y se opera al precio del minuto siguiente.

**Cuatro formas, y ninguna más:**

| | Compra | Vende por fin de la subida |
|---|---|---|
| Cierre (la actual) | al cierre del día | al cierre del día |
| Minuto | en cualquier minuto | en cualquier minuto |
| Compra al minuto | en cualquier minuto | al cierre del día |
| Venta al minuto | al cierre del día | en cualquier minuto |

El límite de pérdida se vigila siempre, en las cuatro. El tope de pérdida diaria también se aplica en el momento.

**Datos:** Binance, del 01/01/2020 al 22/12/2025, y el último año aparte. Las 12 monedas del bot, minuto a minuto. Las que nunca ha usado (las 30 con más volumen de cada mes, incluidas las que desaparecieron), hora a hora, porque son cientos. Para saber si la hora vale como sustituta del minuto, las 12 se miden también hora a hora.

**Dos cuentas:** la actual (0,8 % de comisión, sin apalancar) y la apalancada x2 (0,05 % sobre lo movido más financiación, como en [BOT-APALANCADO](BOT-APALANCADO.md)). Las dos con 0,075 % de spread y deslizamiento.

**Cuál se pone de inicio, para cada cuenta:** la actual, salvo que otra acabe con al menos el mismo dinero **y** sin una bajada mayor en más de 5 puntos, en los dos grupos. Si varias lo cumplen, la de mejor Sharpe medio. Si ninguna lo cumple, operar al minuto queda como opción que la persona puede encender, con el resultado a la vista.

## Resultados

De 200, 2020 a 2025. Entre paréntesis, la peor bajada.

| | 12 monedas, sin apalancar | Monedas nuevas, sin apalancar | 12 monedas, x2 | Monedas nuevas, x2 |
|---|---|---|---|---|
| Cierre | 1.954 (32 %) | 412 (47 %) | 5.572 (55 %) | 323 (79 %) |
| Minuto | 1.675 (33 %) | 454 (45 %) | 5.289 (54 %) | 486 (65 %) |
| Compra al minuto | 2.010 (32 %) | 427 (53 %) | 5.609 (54 %) | 329 (84 %) |
| Venta al minuto | 1.697 (33 %) | 458 (38 %) | 4.669 (57 %) | 466 (62 %) |

Último año, en el mismo orden de filas: 192, 194, 193 y 194; 202, 212, 213 y 201; 191, 196, 194 y 194; 207, 230, 230 y 206.

**Decisión con la regla escrita:**

- **Sin apalancar: empieza al cierre.** «Compra al minuto» gana un poco más en los dos grupos, pero con las monedas nuevas su peor bajada empeora 5,6 puntos y el máximo era 5. «Minuto» y «Venta al minuto» acaban con menos dinero con las 12 monedas del bot. Queda como opción que la persona puede encender.
- **Apalancado: empieza con «Compra al minuto».** Es la única que cumple en los dos grupos (4,6 puntos más de bajada).

Las diferencias son pequeñas y pueden ser casualidad.

**La hora no sustituye bien al minuto** cuando también vende durante el día: con las 12 monedas da 1.732 hora a hora y 1.675 minuto a minuto. Por eso las cifras de «Minuto» y «Venta al minuto» con monedas nuevas son algo optimistas.

**Una corrección durante la medición.** La primera pasada permitía comprar dos veces la misma moneda en un día y el bot no lo hace. Se corrigió y se repitió todo. La decisión era la misma.

**Comprobación.** La lectura a medio día calculada al final del día coincide con la diaria en 29.581 de 29.585 casos.

## Cómo es en la aplicación

`app/bot/eye.py` pide cada minuto la vela del día en curso de las 12 monedas y calcula las condiciones. La previsión de la IA sigue saliendo del último cierre, como en la prueba. Los dos bots comparten esa lectura. No compra dos veces la misma moneda en un día. Vender porque la subida se acaba solo se decide al cierre; el límite de pérdida se vigila siempre.
