# Bot automático: método, resultados y límites

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

El bot compra y vende solo en la cuenta simulada, con precios reales y dinero ficticio. No puede enviar órdenes reales.

**No está demostrado que gane dinero de forma estable.** Con 200, lo medido son céntimos al día, no cientos de euros.

> **Desde el 24/12/2026 apuesta también a la baja y lleva sus propias cuentas**: [BOT-DOS-SENTIDOS.md](BOT-DOS-SENTIDOS.md). Lo que sigue describe la versión anterior, solo al alza y en la cuenta de práctica, y sus mediciones.

## Qué hace

Hay dos bots con las mismas reglas: este y otro [con apalancamiento](BOT-APALANCADO.md), cada uno con su dinero ficticio. Los dos miran el mercado cada minuto y lo enseñan en vivo. Este compra al cierre del día, salvo que se encienda «Comprar en cualquier minuto» ([medición](BOT-MINUTO.md)).

Una vez al día, al cerrar la vela diaria (medianoche UTC), o al arrancar si el PC estaba apagado:

1. Lee 12 criptomonedas y cuenta cuántas de estas 4 condiciones de subida cumplen: Supertrend al alza, medias en orden, máximo de 20 días superado y precio sobre la media de 100 días.
2. Compra con 3 o más, si Bitcoin cumple al menos 2. Vende cuando queda 1 o ninguna.
3. La IA (modelo HAR de la [fase 3](FASE-3.md)) calcula cuánto puede moverse cada una en una semana. No predice la dirección. Con ese dato fija el límite de pérdida y el tamaño de la compra.

Límites: 5 operaciones a la vez, un 25 % del dinero por criptomoneda y un 60 % en total al comprar. Si una crece hasta pesar más del 35 %, en la revisión diaria vende lo que sobra y la deja en el 25 %. Toda compra pasa además por el motor de riesgo de la cuenta.

**Riesgo que baja al ganar.** En cada compra arriesga un 2 % de su dinero. El porcentaje baja a medida que gana, hasta el 1 % cuando ha doblado el presupuesto. Si va perdiendo se queda en el 2 %: no apuesta más para recuperarse. Lo que gana lo reinvierte.

**Tope diario (2 %, se puede cambiar).** Al alcanzarlo deja de comprar hasta el día siguiente (UTC). No vende lo que tiene, así que un día malo puede superar el tope.

## Resultados con 200

Velas diarias de Binance, comisión del 0,80 % por operación más spread y deslizamiento, entrada en la apertura siguiente. Se repite con `python tools/measure_bot.py` desde `backend`.

| | Último año | 2022 a 2025 |
|---|---|---|
| Habría acabado con | 195,22 | 307,57 |
| Media por día | −0,01 | +0,07 |
| Peor bajada desde su máximo | 9,3 % | 28,2 % |
| Peor día | −2,7 % | −7,9 % |
| Operaciones (con ganancia) | 9 (33 %) | 78 (27 %) |
| Comprar las 12 y no tocarlas | −49 % | +14 % |

**Cuánto pudo influir la suerte.** Se rehizo cada periodo 5.000 veces mezclando bloques de 30 días de sus propios resultados:

| | Último año | 2022 a 2025 |
|---|---|---|
| 9 de cada 10 veces acaba entre | 167 y 225 | 138 y 725 |
| Veces que acaba perdiendo | 60 % | 20 % |

Un margen tan ancho impide afirmar que la ventaja sea real.

**Efecto de bajar el riesgo al ganar.** Con el 2 % fijo habría acabado con 195,19 y 296,86, y la peor bajada de 2022 a 2025 habría sido del 30,5 %. La mejora es pequeña y puede ser casualidad. Desde 2019, y antes de limitar el peso de cada moneda, bajar el riesgo ganaba bastante menos: +1.095 % frente a +1.877 %.

**Con criptomonedas que nunca había usado** (2020 a 2025) gana en el 53 % de los periodos de 12 meses, casi como lanzar una moneda, y su peor día fue del −22 %. Detalle en [BOT-MEJORAS.md](BOT-MEJORAS.md).

## Lo que se probó y no funcionó

- **Ocho cambios para ganar más, tres de ellos con una IA nueva.** Ninguno superó la prueba: [BOT-MEJORAS.md](BOT-MEJORAS.md).
- **Apostar también a la baja.** De 2020 a 2025 empeora el resultado en los dos grupos de monedas: [BOT-MEJORAS.md](BOT-MEJORAS.md).
- **Operar varias veces al día.** 12 estrategias, en velas de 15 minutos y de 1 hora: todas pierden después de comisiones. Comprar y vender cuesta alrededor del 1,6 %, y antes de costes las reglas de 1 hora dan entre −0,05 % y +0,30 % por operación.
- **Una IA que elija las entradas** (regresión ridge y gradient boosting, entrenadas solo con el pasado). En 15 minutos y 1 hora, incluso el mejor tercio de operaciones pierde. En 4 horas y 1 día no hay una mejora clara. No se usa.
- **El bot con velas de 4 horas:** −14 % en el último año.
- **Vender todo al llegar al tope diario:** −9,5 % en el último año y −17 % anual de 2022 a 2025. Por eso el tope solo frena compras.

## Límites de estas cifras

- Las 12 criptomonedas son grandes hoy. Las que se hundieron no están, y eso favorece el resultado.
- El último año se reservó hasta elegir el diseño, pero después se consultó con varias versiones (1 día, 4 horas, tres formas del tope y las dos formas de riesgo). Ya no es una prueba limpia.
- Desde 2019 la ganancia depende de pocas compras: tres operaciones suman 677 de 1.938. Por eso ese periodo no se muestra en la aplicación.
- No está demostrado que fijar el tamaño con la IA sea mejor que con un indicador sencillo como el ATR.
- El histórico es de Binance contra USDT y el bot opera con precios de Kraken contra dólar.
- La única prueba limpia es la que empieza al encenderlo: conviene dejarlo meses con dinero ficticio.

## Skills usadas

En `.claude/skills`, de [wshobson/agents](https://github.com/wshobson/agents) (licencia MIT, commit `686b028`). Solo contienen texto y ejemplos: no piden claves ni ejecutan órdenes.

- `backtesting-frameworks`: lista de sesgos con la que se repasó la medición (mirar al futuro, supervivencia, sobreajuste, costes).
- `risk-metrics-calculation`: de aquí sale la idea de medir la suerte con simulaciones. Su ejemplo supone rendimientos con distribución normal y 252 días al año; aquí se mezclan días reales y el año tiene 365.

Añadidas el 26/12/2026 desde skills.sh, sin cambios (licencia MIT; origen y huella en `skills-lock.json`):

- `strategy-pivot-designer`, de tradermonty: cuándo dejar de ajustar una estrategia y qué formas distintas probar. Sus programas leen evaluaciones con el formato de otra skill, `backtest-expert`, que no está instalada; por eso fallan 3 de sus 86 pruebas. Hay que darle los datos en ese formato.
- `mle-workflow`, de affaan-m: método para entrenar la IA, medirla con datos nuevos y volver atrás. Solo texto. No se instala nada de lo que recomienda de su propio paquete.
- `mt5-robot-tester`, de tradermonty: prueba robots de MetaTrader 5 con precios pasados. Necesita Windows y una copia de MetaTrader 5 solo para pruebas, sin ninguna cuenta real iniciada. No se usa `--allow-auto-detect`, que podría abrir un terminal con una cuenta real.
