# El bot de prácticas aprende de sus operaciones: protocolo y resultados

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

La persona pide que el [bot de prácticas](BOT-PRACTICAS.md) aprenda de lo que hace. Se elige una forma sencilla, que se pueda explicar en pantalla y comparar siempre con no haber aprendido.

## Protocolo, escrito antes de medir (24/12/2026)

**Qué cambia:** solo cuánto apuesta. Ni cuándo abre, ni cuándo cierra, ni el límite de pérdida.

**Cómo:** cada operación cerrada da una nota: lo ganado o perdido dividido entre lo que arriesgaba. Para cada grupo se toma la nota media de sus últimas operaciones, como si además tuviera 20 operaciones con nota cero, para que unas pocas no pesen de más. La apuesta se multiplica por 1 + 2 × esa media, entre la mitad y una vez y media.

**Formas, y ninguna más:** por dirección, por criptomoneda, por lo claro que lo veía, y las tres multiplicadas (también entre 0,5 y 1,5). Con memoria de las últimas 200 operaciones.

**Datos:** velas de una hora de 2020 a 2025 y el último año aparte, con las 12 monedas del bot y con otras 12 con historia desde 2020 que no se han usado en este bot: ATOM, ETC, XLM, BCH, VET, ALGO, NEO, IOTA, XTZ, ZEC, DASH y THETA. En todo momento aprende solo de operaciones ya cerradas.

**Decisión:** la persona ha pedido que aprenda, así que se activa la forma que mejore a la apuesta fija en más de los cuatro casos; en empate, la de menor bajada. Si ninguna mejora al menos dos, se activa igualmente la más prudente de ellas, y se dice claramente que en las pruebas no ayudó.

## Resultados

De 200. Entre paréntesis, la peor bajada.

| | 12 del bot, 2020 a 2025 | 12 del bot, último año | Otras 12, 2020 a 2025 | Otras 12, último año |
|---|---|---|---|---|
| Apuesta fija | 618 (48 %) | 112 (54 %) | 83 (76 %) | 201 (22 %) |
| Por dirección | 774 (47 %) | 121 (49 %) | 83 (75 %) | 151 (38 %) |
| Por criptomoneda | 447 (51 %) | 115 (52 %) | 82 (76 %) | 193 (26 %) |
| Por lo claro que lo veía | 638 (47 %) | 115 (51 %) | 88 (74 %) | 192 (26 %) |
| Las tres | 509 (46 %) | 120 (48 %) | 81 (77 %) | 164 (33 %) |

**Se activa «por lo claro que lo veía»**: mejora tres de los cuatro casos. Las mejoras son pequeñas (entre 2 y 21) y en el cuarto empeora 9. No basta para decir que aprender así dé ventaja; puede ser suerte. Con aprendizaje o sin él, el último año pierde con las 12 del bot.

**Con memoria previa.** Empezar el último año recordando las operaciones anteriores fue algo mejor que empezar de cero en los dos grupos: 116 frente a 115 y 196 frente a 192. Por eso el bot empieza con las 200 últimas operaciones que habría hecho en el último año (`school`, en `practice.json`). Las suyas las van sustituyendo.

**Punto de partida (24/12/2026):** cuando ve 3 de 4 condiciones apuesta 1,1 veces lo normal, y con 4 de 4, 0,76. En el último año, verlo más claro no fue mejor señal.

## En la aplicación

- «Qué ha aprendido» enseña cuánto apuesta en cada caso, cuántas operaciones de su memoria son suyas y cuánto ha ganado o perdido por aprender, frente a apostar siempre lo mismo.
- Las operaciones que cierra la persona a mano no cuentan para aprender.
- Los límites no cambian: 60 % en total, límite de pérdida en cada operación y tope diario. Una operación puede llegar al 18 % de su dinero.
- Los otros dos bots no aprenden. Abren muy pocas operaciones al mes, y con tan pocas aprenderían de la suerte.
