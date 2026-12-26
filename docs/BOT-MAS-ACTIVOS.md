# Los cinco bots operan sin esperar y aprenden de cada operación (24/12/2026)

La persona pidió que los cinco bots hagan muchas más operaciones, sin esperar 4 horas, y que cada operación cerrada cambie lo que hacen después. Sabe que en las pruebas sale peor. Todo es dinero ficticio.

## Qué hacen ahora

| Bot | Velas que mira | Operaciones a la vez | Mueve | Pone lo normal si espera más de |
|---|---|---|---|---|
| De prácticas | 15 minutos | 8 | x1 | siempre, está lleno |
| Objetivo grande | 15 minutos | 8 | x3 | -0,2 % |
| Sin apalancar | 1 hora | 5 | x1 | -0,2 % |
| Apalancado | 1 hora | 8 | x2, x3 o x5 | -0,2 % |
| Oro y bolsa | 1 hora | 11 activos | x1 | sigue subidas de 5 a 360 horas |

- **Deciden cada segundo**, con la vela a medias. Cierran cuando llevan una hora con una condición o ninguna de cuatro (ver el final), o al llegar a 2,5 veces el movimiento previsto. No vuelven a entrar en la misma moneda dentro del mismo tramo de 5 minutos.
- **Dos modelos nuevos** (`quick.json`), con los mismos 12 datos que el anterior: 193.452 operaciones pasadas en velas de 15 minutos y 45.541 en velas de una hora, de 12 criptomonedas entre 2021 y 2026. El modelo de velas de 4 horas sigue congelado, solo para la medición de «¿Acierta la IA?».

## Cómo aprenden

Cada bot lleva su cuaderno (`learn.py`). Al cerrar, apunta la diferencia entre lo que ganó y lo que el modelo esperaba, en dos grupos: esa moneda en esa dirección, y ese número de condiciones en esa dirección. Lo que espera de la siguiente es lo que dice el modelo más las dos correcciones. Una corrección es la suma de diferencias entre el número de operaciones más 20, así que al principio cambia poco. Cada operación nueva hace olvidar un 2 % (moneda) o un 1 % (condiciones) de lo anterior. Cada resultado cuenta como mucho un 30 %.

Oro y bolsa no tiene modelo: según gane o pierda con un activo, pone en él entre un 25 % y un 175 % de lo normal.

El cuaderno no se borra al empezar otro intento.

## Pruebas

Cuentas de 500 durante tres meses, empezadas cada 5 días, con precios de cada 5 minutos, costes incluidos y aprendiendo. En cada fecha el modelo solo había visto lo anterior. Los números son 2022-2023, 2024-2025 y 2026.

| Bot | La cuenta de en medio acaba con | Pierden dinero (de cada 100) | Operaciones cerradas al día |
|---|---|---|---|
| De prácticas | 212, 246, 223 | 100, 100, 100 | 36 a 38 |
| Objetivo grande x3 | 230, 235, 288 | 100, 96, 100 | 9 a 12 (17 a 25 la primera semana) |
| Sin apalancar | 451, 422, 415 | 75, 82, 91 | 4 a 5 |
| Apalancado x2 | 385, 362, 368 | 79, 86, 98 | 6 a 7 |
| Apalancado x3 | 321, 291, 303 | 84, 86, 100 | 6 a 7 |
| Apalancado x5 | 208, 177, 183 | 90, 87, 100 | 6 a 7 |

**Operar más pierde dinero en casi todas las cuentas.** Con la espera de 4 horas, las cuentas de un año sin apalancar acababan en medio con unos 590 a 680 (docs/BOT-CAMBIO-DE-ESTRATEGIA.md).

**Aprender ayuda sobre todo a operar menos en lo que va mal.** «Objetivo grande» sin aprender se quedaba casi sin nada en más de la mitad de las cuentas; aprendiendo, en ninguna. En «De prácticas» apenas cambia nada, porque está siempre lleno. En «Sin apalancar» no mejora de forma clara (sin aprender: 427, 451, 390).

**Oro y bolsa.** Solo con oro, de noviembre de 2025 a mayo de 2026: 35 cuentas de tres meses, en medio 488, pierden 57 de cada 100, unas 3 ventas al día. De las acciones, Kraken solo da un mes de velas de una hora: con los once activos salen unas 11 ventas por día de mercado, y son muy pocos días para saber si gana.

**Límites.** Las formas se eligieron para operar más, no para ganar, y se miraron nueve en estos mismos años. La aplicación decide cada segundo y la prueba cada 5 minutos, así que puede entrar y salir algo más. La prueba no incluye monedas que desaparecieron.

Estudio: `bot/estudio/activos/` en los archivos del proyecto.

## No se paran cuando les va mal (26/12/2026)

**Qué pasaba.** El tope de -0,2 % incluía lo aprendido. Cada pérdida bajaba lo que esperaban, hasta que casi nada lo pasaba. Sin operaciones nuevas tampoco cambiaba lo aprendido, así que se quedaban parados. El 26/12 «Objetivo grande» tenía 1 operación de 8 y «Apalancado» 6 de 8. La persona lo vio como una avería y pidió corregirlo.

**Qué hacen ahora.** Llenan siempre sus huecos con lo mejor que haya. Si esperan perder más de un 0,2 %, ponen la cuarta parte de lo normal (al menos 10 dólares). «De prácticas» no cambia.

**Pruebas**, mismas cuentas de tres meses, empezadas cada 12 días. Dinero final de la cuenta de en medio en 2022-2023, 2024-2025 y 2026:

| Forma | Objetivo grande x3 | Apalancado x2 | Sin apalancar |
|---|---|---|---|
| Antes: no entra | 229, 235, 268 | 404, 360, 369 | 458, 424, 420 |
| Siempre lleno, con lo normal | 50, 50, 50 | 340, 301, 246 | 446, 423, 396 |
| Siempre lleno, con la mitad | 73, 87, 79 | 384, 347, 337 | 456, 442, 428 |
| **Siempre lleno, con la cuarta parte (puesta)** | 113, 115, 110 | 394, 378, 375 | 463, 444, 449 |

«Apalancado» y «Sin apalancar» quedan parecido o algo mejor operando más. **«Objetivo grande» pierde más**: pasa de unas 11 a unas 37 operaciones al día y paga más comisiones. Todos siguen perdiendo en la cuenta de en medio. Se miraron 10 formas. Estudio: `unstick*.py`.

Las tablas de «Pruebas» de arriba son de la regla anterior; la pantalla enseña las nuevas (`quick_tests.json`).

## No cierran por falsas alarmas (26/12/2026)

**Qué pasaba.** Se usó la skill `strategy-pivot-designer` con las operaciones reales. Los bots de IA entraban con 2 condiciones de 4 y salían en el instante en que quedaba 1. «De prácticas» cerró 51 de 107 operaciones en menos de 5 minutos, y «Objetivo grande» 21 de 51. Cada una paga comisión.

**Qué hacen ahora.** Entran igual que antes, en cualquier segundo. Cierran cuando el movimiento lleva **una hora seguida** parado (`CALM`). Si vuelve antes, siguen dentro. El límite de pérdida sigue actuando al instante. Vale para los cuatro bots de IA.

**Pruebas.** 18 formas escritas antes de medir (6 de salir por 3 de entrar), con cuentas de tres meses y la cuarta parte de arriba. Dinero de la cuenta de en medio en 2022-2023, 2024-2025 y 2026:

| Cierra | De prácticas | Objetivo grande x3 | Apalancado x2 | Sin apalancar |
|---|---|---|---|---|
| Al instante (antes) | 213, 254, 231 | 113, 115, 110 | 394, 378, 375 | 463, 444, 449 |
| Tras 15 minutos | 308, 322, 299 | 202, 202, 167 | 417, 398, 442 | 474, 455, 458 |
| **Tras 1 hora (puesta)** | 367, 390, 382 | 264, 254, 246 | 427, 407, 458 | 478, 459, 479 |
| Tras 4 horas | 414, 431, 452 | 292, 316, 378 | 434, 463, 483 | 482, 473, 514 |

Mejora en los cuatro bots y en los tres periodos. **La cuenta de en medio sigue perdiendo dinero.** «Objetivo grande» pasa de unas 37 a unas 15 operaciones al día, con sus 8 huecos llenos casi siempre. Con 4 horas pierden todavía menos, pero cierran unas 8 al día. La persona eligió una hora. Pedir además que la señal aguante antes de entrar mejora poco y los haría esperar, así que no se ha puesto.

**x500 solo con Bitcoin**, con la regla de retirar: de cada 500 vuelven 379 ±136 en 2025 y 286 ±94 en 2026, frente a 328 ±95 y 271 ±69 con las tres monedas. La diferencia cabe en la suerte, así que no se cambia.

La pantalla enseña las pruebas nuevas. Estudio: `steady*.py` y `turbo_btc.py`.
