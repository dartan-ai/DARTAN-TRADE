# Los cinco bots operan sin esperar y aprenden de cada operación (24/12/2026)

La persona pidió que los cinco bots hagan muchas más operaciones, sin esperar 4 horas, y que cada operación cerrada cambie lo que hacen después. Sabe que en las pruebas sale peor. Todo es dinero ficticio.

## Qué hacen ahora

| Bot | Velas que mira | Operaciones a la vez | Mueve | Entra si espera más de |
|---|---|---|---|---|
| De prácticas | 15 minutos | 8 | x1 | siempre, está lleno |
| Objetivo grande | 15 minutos | 8 | x3 | -0,2 % |
| Sin apalancar | 1 hora | 5 | x1 | -0,2 % |
| Apalancado | 1 hora | 8 | x2, x3 o x5 | -0,2 % |
| Oro y bolsa | 1 hora | 11 activos | x1 | sigue subidas de 5 a 360 horas |

- **Deciden cada segundo**, con la vela a medias. Cierran en cuanto queda una condición o ninguna de cuatro, o al llegar a 2,5 veces el movimiento previsto. No vuelven a entrar en la misma moneda dentro del mismo tramo de 5 minutos.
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
