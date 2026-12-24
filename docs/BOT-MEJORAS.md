# Mejoras del bot: protocolo y resultados

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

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

## Resultados

El protocolo se guardó en el repositorio antes de medir. Se probaron los 8 cambios y ninguno más. Al preparar los datos se añadió un detalle: si el precio salta a más del triple o a menos de un tercio de un día a otro, la serie también se corta, porque suele ser un cambio de denominación.

**Selección: las 12 del bot, de 2020 a 2025.**

| | Sharpe | Peor bajada | Mejora en | ¿Pasa? |
|---|---|---|---|---|
| Bot actual | 0,89 | 54,5 % | | |
| V1 ATR, sin IA | 0,82 | 39,0 % | 38 % | No |
| V2 IA ordena | 0,89 | 57,5 % | 46 % | No |
| V3 IA veta | 0,91 | 53,0 % | 61 % | No |
| V4 IA reduce el riesgo | 0,84 | 55,8 % | 24 % | No |
| V5 límite que sube | 1,02 | 22,4 % | 62 % | No |
| V6 menos inversión si Bitcoin se agita | 0,90 | 54,0 % | 88 % | Sí |
| V7 más de la mitad subiendo | 0,88 | 54,0 % | 36 % | No |
| V8 órdenes límite | 0,91 | 53,8 % | 100 % | Sí |

**Confirmación: criptomonedas que el bot nunca había usado.** Pasaron dos cambios, así que el listón era el 97,5 %.

| | Sharpe | Peor bajada | Mejora en | ¿Se acepta? |
|---|---|---|---|---|
| Bot actual | 0,35 | 53,8 % | | |
| V6 | 0,37 | 54,8 % | 69,9 % | No |
| V8 | 0,37 | 52,6 % | 97,1 % | No, por poco |

**El bot se queda como está.** V8 fue lo más cerca: ahorra comisiones, pero solo suma alrededor de medio punto al año, y con velas diarias no se sabe con seguridad qué órdenes límite se habrían cumplido.

La IA ordena las monedas algo mejor que el azar (correlación media por año entre 0,03 y 0,14), pero esa ventaja no llega a convertirse en más ganancia después de comisiones. Dejar la IA actual en vez del ATR tampoco tiene una ventaja demostrada: V1 fue peor en el 62 % de las mezclas.

## ¿Es capaz de ganar dinero?

| De 2020 a 2025 | Las 12 del bot | Las que nunca había usado |
|---|---|---|
| Periodos de 12 meses que acaban ganando | 66 % | 52 % |
| Resultado típico de 12 meses | +20 % | +0,8 % |
| Mezclas que acaban ganando tras los 6 años | 99 % | 80 % |
| Peor día | −26,8 % | −26,7 % |

La segunda columna es la más fiable: las 12 del bot son las que hoy siguen siendo grandes, y eso infla la primera. **En un año cualquiera, ganar es casi como lanzar una moneda.** El 95 % no se alcanza.

En los dos grupos, el último año termina en 195,2 de 200 (−2,4 %).

## Un riesgo que no se veía

El peor día (19/05/2021) DOGE pesaba el 70 % del dinero del bot. Los topes del 25 % por moneda y el 60 % en total se aplican al comprar, no después: si una sube mucho, pasa a pesar demasiado. La tabla de la aplicación empieza en 2022 y no lo muestra, por eso se hizo el segundo estudio, más abajo.

Los datos y guiones de estos estudios no están en el repositorio.

## Segundo estudio: límite por moneda

**Protocolo, escrito antes de medir.** Un solo cambio, sin probar otros valores: si al cierre del día una moneda pesa más del 35 % del dinero del bot, en la apertura siguiente vende lo que sobra hasta volver al 25 %, el tope que ya usa al comprar. El margen entre 25 % y 35 % evita pagar comisiones por ajustes pequeños.

No se busca ganar más, sino perder menos en un mal día. Con los mismos datos, fechas y costes, se acepta si:

1. En los dos grupos, el peor día y la peor bajada son menores.
2. En ninguno empeora claramente el resultado para el riesgo que corre: el Sharpe tiene que mejorar en al menos el 20 % de las mezclas.

Esta prueba no es a ciegas: la idea sale de haber visto el 19/05/2021 en estos mismos datos.

**Resultado: se acepta.** De 2020 a 2025:

| | Las 12, antes | Las 12, con límite | Nunca usadas, antes | Nunca usadas, con límite |
|---|---|---|---|---|
| Peor día | −26,8 % | −13,6 % | −26,7 % | −22,1 % |
| Peor bajada | 54,5 % | 32,7 % | 53,8 % | 47,5 % |
| 200 acaban en | 2.137 | 1.856 | 373 | 407 |
| Periodos de 12 meses que ganan | 66 % | 66 % | 52 % | 53 % |
| El Sharpe mejora en | | 99 % | | 96 % |

- **Lo que cuesta:** con las 12 del bot se gana menos, 1.856 en vez de 2.137, porque se venden parte de las que más suben. En el otro grupo ganó algo más, pero con un solo recorte eso puede ser casualidad.
- **Actúa muy poco:** 4 recortes en un grupo y 1 en el otro, en seis años. Con tan pocos casos, los porcentajes de mejora dicen poco.
- **No cambia los periodos que muestra la aplicación** (2022 a 2025 y último año): en ellos ninguna de las 12 llegó al 35 %.
- **No hace que el bot gane más a menudo.** Un día puede seguir perdiendo más de un 20 %.

## Tercer estudio: apostar también a la baja

**Protocolo, escrito antes de medir (23/12/2026).** La persona pide que el bot pueda ganar también cuando el precio cae. Se prueba una sola versión, espejo de las reglas actuales, sin buscar otros valores:

- **Cuándo apuesta a la baja:** la moneda cumple 3 de 4 condiciones de bajada y Bitcoin al menos 2. Las condiciones son las de subida al revés: Supertrend a la baja y precio bajo la media de 200 días, medias en orden descendente, lo último fue perder el mínimo de 20 días (y no superar el máximo de 10) y precio bajo la media de 100 días. Cierra cuando queda 1 o ninguna.
- **Límites:** los mismos que al comprar, compartidos entre subidas y bajadas: 5 operaciones, 25 % por moneda, 60 % en total, riesgo del 2 % que baja al ganar, límite de pérdida a la misma distancia pero por encima, recorte al 35 % y tope diario. Sin apalancamiento: cada apuesta está cubierta entera con dinero del bot.
- **Costes:** los del margen al contado de Kraken: 0,80 % al abrir y al cerrar, más 0,02 % de apertura y 0,02 % cada 4 horas (0,01 % en Bitcoin), más spread y deslizamiento. Si el precio salta por encima del límite de pérdida, cierra al precio de apertura, aunque pierda más de lo previsto.
- **Solo como información:** lo mismo con costes de futuros (0,05 % por operación, sin contar la financiación, que puede sumar o restar).

**Se acepta si**, comparado con el bot actual: el Sharpe mejora en al menos el 80 % de las mezclas con las 12 del bot y en al menos el 95 % con las que nunca ha usado (2020 a 2025), la peor bajada no empeora más de 2 puntos en ninguno, y en el último año no acaba peor en ninguno de los dos.

El último año no se ha mirado con apuestas a la baja, pero ya se sabe que casi todo cayó. Es el escenario más favorable para esta idea.

**Resultado: no se acepta.** Costes de margen, 200 de partida.

**Corrección del 24/12/2026.** La primera medición tenía un error: la condición de Supertrend a la baja nunca se cumplía, así que en la práctica pedía 3 de 3. Se corrigió y se repitió todo. La conclusión no cambia. Antes ponía 1.317 y 371 de 2020 a 2025, y 201,5 y 200,9 en el último año.

| | Las 12 del bot | Las que nunca había usado |
|---|---|---|
| 2020 a 2025, solo compras | 1.856 | 407 |
| 2020 a 2025, también a la baja | 1.250 | 339 |
| Peor bajada | 32,7 % a 40,8 % | 47,5 % a 51,4 % |
| Apuestas a la baja que ganan | 17 % de 81 | 25 % de 87 |
| El Sharpe mejora en | 1 % (hacía falta 80 %) | 20 % (hacía falta 95 %) |
| Último año, solo compras | 195,2 | 195,2 |
| Último año, también a la baja | 199,5 | 197,4 |

- **Ni en el escenario más favorable compensa claramente.** En el último año el mercado cayó cerca de la mitad y apostar a la baja sumó entre 2 y 4. Esa ganancia viene de apuestas aún abiertas al final: las ya cerradas perdieron 11 y 7.
- **Por qué falla:** las caídas de las criptomonedas tienen rebotes bruscos que hacen saltar el límite de pérdida, y mantener la apuesta cuesta un 0,12 % al día (0,06 % en Bitcoin).
- **Con costes de futuros** tampoco pasaría la prueba: mejora en el 8 % y en el 38 % de las mezclas. En el último año acabaría en 230,2 y 214,8, sin contar la financiación.
- **El grupo de confirmación favorece a esta idea,** porque incluye monedas que se hundieron y que en Kraken quizá no se puedan vender en corto.
