# Que aprendan mejor: protocolo escrito antes de medir (24/12/2026)

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

**Qué falló.** El repaso de «objetivo grande» simula una sola cuenta con x5 y 12 monedas durante 30 días. A las 11:08 daba 646 a una forma y seis horas después 435 a la misma: es casi todo azar.

**Formas de aprender que se prueban, y ninguna más:**
- **Instalada:** el repaso actual, cada 4 horas.
- **Sin aprender:** 3 de 4 condiciones, las dos direcciones, si Bitcoin acompaña.
- **Muchas operaciones:** compara las 18 formas por lo que ganó de media cada operación suelta, después de costes, en unas 100 monedas y 180 días. Se añaden 300 operaciones de resultado cero para que unas pocas no manden.
- **IA:** un modelo (gradient boosting) aprende de todas las operaciones pasadas de esas monedas lo que cabe esperar de la siguiente. Mira condiciones, impulso, previsión de movimiento, Bitcoin, cuántas monedas suben, el índice de miedo y codicia, la hora y cómo salieron las últimas 30 días en esa dirección. Se vuelve a entrenar cada 90 días solo con operaciones ya cerradas. Entra solo si espera ganar y ordena por lo que espera.
- Cada una, con y sin **límite que sigue al precio** (a 2,5 veces la previsión, nunca retrocede), que es lo que más ayudaba en el estudio [AdaptiveTrend](https://arxiv.org/abs/2602.11708).

**Cómo se mide.** Los 20 grupos de 12 monedas de siempre, cuentas de 500 con x5, 3 operaciones y 2 de prueba, comisiones, deslizamiento e intereses. Nota: media del logaritmo de lo que queda al año (o al llegar a 4.000, o a 50). **Se elige** la mejor media de 2021-2022 y 2023, si gana a la instalada en los dos. **Se instala** si también le gana en 2024-2025 y en 2026. 2024-2025 ya se miró en estudios anteriores; 2026 casi nada.

## Fuentes nuevas, escrito antes de medirlas

Con la IA de arriba se prueba cada fuente quitándola o añadiéndola: miedo y codicia, cuántas monedas suben, su experiencia reciente (30 días), la hora, el estado del mercado (caída de Bitcoin desde su máximo del año, monedas sobre su media de 200 días y fuerza de las demás frente a Bitcoin, que son las piezas de `crypto-regime-analyzer` con historia) y la financiación de los futuros. **Medida:** correlación entre lo que esperaba y lo que pasó, cada año de 2021 a 2026, media de 3 semillas. **Se queda** la que la mejora en al menos 4 de los 6 años y también de media.

# Resultados (24/12/2026)

**Ninguna forma nueva cumple la regla, así que no se instala ninguna.** Se probaron 8 combinaciones (4 formas de aprender, con y sin límite que sigue al precio), una sola vez cada una. Diferencia de nota con la instalada, y en cuántos de los 20 grupos la mejora:

| Forma | 2021-2022 (elige) | 2023 (elige) | 2024-2025 | 2026 |
|---|---|---|---|---|
| Instalada, límite que sigue | +0,01 (7) | −0,19 (4) | −0,08 (10) | −0,30 (5) |
| Sin aprender | −0,08 (7) | +0,04 (6) | −0,12 (7) | +0,38 (15) |
| Sin aprender, límite que sigue | +0,05 (12) | −0,11 (6) | −0,16 (9) | −0,35 (6) |
| Muchas operaciones | +0,21 (12) | −0,01 (8) | −0,25 (2) | −0,24 (6) |
| Muchas operaciones, límite que sigue | +0,28 (14) | −0,29 (0) | −0,23 (4) | −0,07 (9) |
| IA | −0,33 (3) | −0,32 (2) | +0,02 (10) | **+1,35 (19)** |
| IA, límite que sigue | −0,09 (5) | −0,20 (4) | +0,12 (14) | +0,31 (12) |

La instalada llega a 4.000 en 16, 6, 8 y 4 de cada 100 cuentas, y se arruina en 84, 89, 87 y 58 (2026 tiene cuentas de menos de un año). Tampoco se distingue con claridad de no aprender nada.

**La IA en 2026 llama la atención y no se instala.** Perdió contra la instalada en los dos periodos que servían para elegir. Quedarse con ella por 2026 sería escoger después de ver el resultado, entre 8 combinaciones y 4 periodos. Además 2026 es menos de un año, con 35 fechas de salida que se pisan entre sí y grupos que comparten monedas. Lo que sí justifica es probarla con datos que todavía no existen.

**Fuentes nuevas**, correlación media entre lo esperado y lo ocurrido (7 variantes de la IA, 3 semillas cada una). La IA con todo da 0,125:

| Fuente | Con ella | Sin ella | Años que ayuda | Se queda |
|---|---|---|---|---|
| Miedo y codicia | 0,125 | 0,129 | 3 de 6 | No |
| Cuántas monedas suben | 0,125 | 0,132 | 2 de 6 | No |
| Experiencia de los últimos 30 días | 0,125 | 0,121 | 5 de 6 | Sí |
| Hora | 0,125 | 0,131 | 1 de 6 | No |
| Estado del mercado (piezas de `crypto-regime-analyzer`) | 0,113 | 0,125 | 3 de 6 | No |
| Financiación de Bitcoin | 0,122 | 0,125 | 3 de 6 | No |

Las diferencias son pequeñas, del tamaño que puede dar el azar, también la de la experiencia. Esta tabla usa todos los años, 2026 incluido, así que una IA rehecha con ella ya no tendría en el pasado un periodo sin mirar.

**Límites.** Los periodos no son del todo independientes: una cuenta que empieza a finales de uno sigue hasta un año dentro del siguiente. Los archivos pueden no incluir monedas que desaparecieron, y eso haría que todo pareciera mejor de lo que fue.

## Skills revisadas

- `backtest-expert` (tradermonty): no se añade. Explica cómo probar estrategias, que es lo que ya hace `backtesting-frameworks`, instalada aquí, y tiene un aviso de seguridad de Snyk.
- `signal-postmortem` (tradermonty): no se añade, porque no pasó la revisión de seguridad de Snyk. Su idea sí se aprovecha: ahora cada operación cerrada dice si acertó la dirección y cuánto se fue en costes.
- `scikit-learn` (K-Dense): no se añade. La IA de esta prueba ya usa esa librería y no ha pasado.
- `ccxt-python`: no se añade. Sirve para conectar con exchanges, y aquí no se conecta ninguno.
- `crypto-regime-analyzer`: sigue instalada para consultar el mercado. Sus piezas con historia no mejoraron la IA, así que los bots no la usan.

# Qué cambia en la aplicación

- Cada bot tiene «Últimas 24 horas»: cuántas operaciones cerró, en cuántas ganó, los costes, la mejor y la peor.
- Cada operación cerrada se despliega: si acertó, cuánto movió el precio, entrada, salida, costes y lo que decidió al abrir.
- Cada bot dice si aprende. **Aprenden** «objetivo grande» (cómo entrar) y el de prácticas (cuánto apostar). **No aprenden** los dos de velas diarias ni el «rápido», que solo lleva un cuaderno.
