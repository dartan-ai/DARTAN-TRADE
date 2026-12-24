# La IA a prueba, sin apostar: reglas escritas antes de empezar (24/12/2026)

> Desde el 24/12/2026 cuatro bots ya operan con esta IA y dinero ficticio, con las reglas de [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esta medición sigue aparte y no ha cambiado.

En [las pruebas de aprendizaje](BOT-APRENDER-MEJOR.md) la IA fue mejor que la forma instalada en 2026 y peor en 2021-2022 y 2023. Con precios que ya se han mirado no se puede saber si fue suerte. Aquí predice con precios que todavía no existen. **No abre nada ni cambia cómo opera ningún bot.**

**Qué predice.** Cada vez que una de las 12 criptomonedas pasa a cumplir 2, 3 o 4 condiciones en una dirección, en velas de 4 horas, apunta cuánto espera ganar con esa operación después de costes. La operación acaba como en las pruebas: cuando queda 1 condición o ninguna, o en su límite de pérdida. Entraría si espera ganar.

**El modelo.** Gradient boosting con los mismos ajustes de las pruebas. Usa solo 12 datos que se pueden calcular aquí: los de la moneda y los de Bitcoin. Aprendió de las operaciones de 103 monedas de 2020 a diciembre de 2026 y queda **congelado**: no se vuelve a entrenar durante la prueba. No es exactamente la IA que brilló en 2026, que usaba además otras monedas, el índice de miedo y la hora, y se volvía a entrenar cada 90 días.

**Con qué se compara.** Con la forma de entrar que tenga «objetivo grande» en ese momento, sobre las mismas ocasiones. Se mira lo que gana de media cada operación, después de costes y sin apalancar. Cada resultado se limita a ±30 % para que uno solo no decida.

**Cuántas hacen falta: las primeras 1.800 predicciones, ya terminadas.** Salen unas 5 al día, así que es alrededor de un año. Sale de repetir la comparación con las 12 monedas entre 2021 y 2026. El margen de error se calcula por semanas, porque las monedas se mueven juntas:

| Predicciones | Tiempo | Margen de error de la diferencia |
|---|---|---|
| 445 | 3 meses | 1,4 a 1,6 puntos |
| 891 | 6 meses | 1,0 a 1,2 |
| **1.782** | **1 año** | **0,7 a 0,8** |
| 7.127 | 4 años | 0,3 a 0,4 |

Añadir más monedas no lo acorta: con las 103, un año deja casi el mismo margen.

**Cuándo pasa.** Al terminar esas 1.800, y no antes, si se cumplen las dos cosas: lo que aceptó gana de media más de cero, y supera a la forma actual en más de 2 veces el margen de error. Si no, no pasa. Hasta entonces la pantalla enseña cómo va, sin sacar conclusiones.

**Lo que esta prueba no puede ver.** Solo detecta diferencias grandes, de unos 2 puntos por operación. Entre 2021 y 2026 este modelo, vuelto a entrenar cada 90 días, sacó de media casi lo mismo que la forma actual (0,05 a 0,1 puntos). Lo más probable es que no pase. Su puntería para ordenar operaciones (correlación 0,08) tampoco es mejor que la de fijarse solo en si la apuesta es a la baja (0,10), y por eso no se usa para decidir.

**Si el PC está apagado**, al volver calcula las predicciones que faltan con los datos que había en cada momento, hasta 90 días atrás. Quedan marcadas y cuentan, porque el modelo no ha cambiado.
