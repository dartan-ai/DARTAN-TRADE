# Bot «rápido»: al estilo de MetaTrader (24/12/2026)

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

La persona pregunta por qué los bots no hacen lo que hace la gente que gana mucho en un momento con muy poco dinero. Este bot aparte lo imita con 500 ficticios: euro, libra, dólar australiano y oro, todos contra el dólar, con operaciones de 15 minutos como mucho y hasta x500.

## Qué hace

- Mira los precios de Kraken cada segundo. El oro es PAX Gold (PAXG), que sigue su precio.
- **Entra** a favor del movimiento cuando el último minuto da un arreón de 4,5 veces lo normal, o cuando la última hora ha subido o bajado 2 veces lo normal y lo que se mueve en 15 minutos es al menos 3 veces lo que cuesta operar.
- **Tres condiciones**: la última hora va hacia ese lado, el último minuto también, y se mueve al menos 3 veces lo que cuesta. Con 2 pone el 60 % de su dinero y con 3 el 95 %. Con menos no entra.
- **Sale** ganando 3 veces lo que suele moverse en 15 minutos, perdiendo 1 vez, o a los 15 minutos.
- **Apalancamiento**: x30 de salida (x20 en dólar australiano y oro), los máximos europeos para particulares. Se puede subir a x50, x100, x200 y x500 en los cuatro.
- **Cierre forzoso** si queda la mitad de lo puesto como garantía. No puede deber dinero.
- Con 50 o menos acaba el intento y empieza otro con 500.

## Qué cobra

La diferencia entre compra y venta es la de Kraken en ese momento, y como poco un 0,009 % en euro, 0,011 % en libra, 0,017 % en dólar australiano y 0,010 % en oro, ida y vuelta. Se añade un 0,001 % por lado de deslizamiento. Los mínimos son un **supuesto** sobre cuentas normales sin comisión aparte, no la tarifa de un bróker concreto. Las operaciones al alza pagan además el interés diario de los otros bots.

No recorre el libro de Kraken: con x500 mueve más de 200.000 y el oro de Kraken no siempre tiene tanto. Supone, como en un bróker, que le dan el precio que se ve.

## La prueba

Precios de compra y venta de Dukascopy, copiados en Hugging Face (`expected-value/dukascopy-ticks` y `CarlosSilva1/xauusd-ticks`), de noviembre de 2025 a mayo de 2026, pasados a uno por segundo. Entra y sale con el precio del segundo siguiente.

1. De noviembre a enero se probaron 864 formas: a favor y en contra, con ventanas de 10 segundos a 1 hora. Solo una quedó por encima de cero, con 4 operaciones al día, lo que se espera por suerte entre tantas. Se escogieron las dos menos malas que hacían al menos 10 al día y se juntaron. Se quitaron las entradas con 1 condición.
2. De febrero a mayo se comprobó el resultado.

| | Noviembre a enero | Febrero a mayo (no visto) |
|---|---|---|
| Operaciones | 1.581 | 2.949 |
| Al día | 24 | 32 |
| Aciertos | 34 % | 35 % |
| Media por operación antes de costes | -0,0016 % | -0,0053 % |
| Media por operación con costes | -0,018 % | -0,022 % |
| Con 2 condiciones | -0,021 % | -0,019 % |
| Con 3 condiciones | -0,013 % | -0,027 % |

Cuentas de 500 empezadas cada día laborable de febrero a mayo (65, que se solapan entre sí):

| Nivel | La mitad duró | Doblaron en algún momento | Llegaron a 4.000 | Acabaron con 50 o menos |
|---|---|---|---|---|
| x30 | 35 días | 2 % | 0 % | 83 % |
| x50 | 13 días | 11 % | 0 % | 100 % |
| x100 | 5 días | 14 % | 0 % | 100 % |
| x200 | 38 horas | 26 % | 0 % | 100 % |
| x500 | 10 horas | 28 % | 2 % | 100 % |

**No gana dinero con ningún nivel.** Subir el apalancamiento da más cuentas que doblan un rato y todas acaban antes. Apostar más cuando lo ve más claro tampoco ayudó: en los datos no vistos, las de 3 condiciones salieron peor. Se hace así porque la persona lo pidió, con dinero ficticio.

Una primera versión medía cuánto se mueve el precio segundo a segundo. Se cambió a movimientos de un minuto, para que en Kraken signifique lo mismo, y se repitió la prueba sin tocar nada más. Los resultados se parecían: -0,024 % por operación en los meses no vistos.

## Qué no mide

- **Sí hay datos para medir segundos**, pero de otro proveedor. No recogen el retraso ni los rechazos de un bróker real, que empeorarían el resultado.
- La prueba va con el mercado mundial abierto. Kraken no cierra, y con el mercado cerrado (fines de semana, 25 de diciembre y 1 de enero) el bot sigue con sus precios y lo avisa en su página. Eso no está probado.
- Son siete meses. Otro periodo puede salir distinto.

El código del bot se comparó con el del estudio segundo a segundo, durante 6 horas de euro y de oro: vio las mismas ocasiones.
