# Bot que mira el mercado cada minuto: protocolo y resultados

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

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

# Los cuatro bots, en cualquier segundo (24/12/2026)

La persona pide que los cuatro bots operen cuando quieran, cada segundo, sin esperar a que cierre la vela. Se hace porque lo pide, con dinero ficticio. Lo que se mide es cuánto operan y cuánto se va en comisiones, para enseñárselo y para decidir una sola cosa.

## Protocolo, escrito antes de medir

- Últimos 60 días, minuto a minuto, las 12 criptomonedas, con las mismas reglas y la vela a medias. Un minuto se queda corto frente a un segundo: en vivo operarán algo más.
- Costes: 0,05 % de comisión y 0,075 % de deslizamiento por lado.
- **Volver a entrar.** Con el precio justo en el borde de una condición, abriría y cerraría lo mismo sin parar. Se comparan dos formas: sin freno, y pidiendo que el precio se haya movido desde el último cierre de esa moneda, en esa dirección, al menos lo que cuesta entrar y salir (0,3 %). No es una espera: si el precio se mueve, puede volver al segundo.
- El freno se pone solo si reduce las comisiones a la mitad o más. Si no, se deja sin freno.

## Resultados

60 días hasta el 30/11/2026. Cierres al día, comisiones y dinero al final. Los bots de prácticas, sin apalancar y apalancado empiezan con 200, y «objetivo grande», con 500.

| Bot | Al cierre de la vela | En cualquier momento, sin freno | Con freno |
|---|---|---|---|
| Objetivo grande, forma de partida | 0,4 al día, 16, 982 | 0,9 al día, 33, 776 | 0,6 al día, 23, 833 |
| Objetivo grande, la forma de ahora | 0,4 al día, 13, 1.286 | 1,4 al día, 51, 956 | 0,9 al día, 35, 1.079 |
| De prácticas | 4,5 al día, 6, 167 | 9,7 al día, 12, 171 | 7,5 al día, 9, 177 |
| Sin apalancar | 0,2 al día, menos de 1, 207 | 1,2 al día, 1, 200 | 0,8 al día, 1, 201 |
| Apalancado x2 | 0,2 al día, 1, 205 | 1,5 al día, 3, 192 | 0,9 al día, 2, 196 |

- **Sin freno.** El freno quita entre una cuarta parte y un tercio de las comisiones, no la mitad que pedía la regla.
- Operar en cualquier momento dio menos dinero en cuatro de las cinco filas. Son 60 días de un solo periodo: no demuestra nada en ninguna dirección. Se hace porque la persona lo ha pedido.
- No se ha medido segundo a segundo. En vivo puede operar más que en esta tabla.

## Cómo queda

- `app/bot/live.py` prepara las velas cerradas una vez y con cada precio calcula las condiciones en microsegundos. Comprobado: da lo mismo que la tabla entera.
- Cada segundo miran todos los precios. Deciden en cuanto cambia una condición, y al menos cada 10 segundos lo repasan todo. Las velas nuevas y el repaso de cada 4 horas van aparte, para no frenar las decisiones.
- Las criptomonedas llegan en directo; las acciones, fondos y metales, cada 4 segundos.
- Ya no hay máximo de 5 operaciones: abren mientras les quede dinero (hasta el 95 %). «Objetivo grande» sigue con 3 normales y 2 de prueba, que ya usan todo su dinero.
- Sin tope de pérdida diaria. Se mantiene el límite de pérdida de cada operación.
- La migración 0014 guarda en `state.before_live` los ajustes anteriores. Volver a la 0013 los devuelve.

## Más dinero en los tres pequeños (24/12/2026)

La persona pide que jueguen con más dinero. Pasan de 200 a 500 ficticios (migración 0015, que guarda el importe anterior). El añadido no cuenta como ganancia. No sube el apalancamiento.

Con dinero libre agrandan las operaciones que tienen pequeñas, si siguen cumpliendo las condiciones de entrada y les falta al menos la mitad de lo que ya mueven. El límite de pérdida no cambia. No se ha medido con el pasado: solo reparte antes el dinero que ya podían usar.

500 ficticios es el dinero de salida de los cuatro bots, de cada intento nuevo y de cualquier bot futuro, y el que se usará en las próximas pruebas con datos del pasado. Las tablas anteriores a esta fecha parten de 200.
