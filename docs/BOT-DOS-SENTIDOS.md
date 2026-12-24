# Bots que apuestan al alza y a la baja

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

Desde el 24/12/2026 los dos bots de velas diarias, el [sin apalancar](BOT.md) y el [apalancado](BOT-APALANCADO.md), abren operaciones que ganan si el precio sube y otras que ganan si baja. Lo decidió la persona conociendo las pruebas en contra: quería que operasen también cuando todo cae. Es dinero ficticio y se puede apagar en Ajustes.

## Reglas

- Para la bajada valen las mismas cuatro condiciones al revés: Supertrend a la baja, medias en orden de bajada, mínimo de 20 días perdido (hasta superar el máximo de 10) y precio bajo la media de 100 días.
- Abre con 3 o más en un sentido, si Bitcoin cumple al menos 2 en ese mismo sentido. Cierra cuando queda 1 o ninguna, al cierre del día. El límite de pérdida se vigila cada 2 segundos, y a la baja está por encima del precio.
- Mira cada minuto y puede abrir en cualquiera. Importes y topes no cambian: 5 operaciones, 25 % por moneda, 60 % en total, 2 % de riesgo.
- Una operación a la baja no paga ni cobra por mantenerla. En la realidad a veces se cobra y a veces se paga.

**El bot sin apalancar cambia de cuentas.** Antes compraba al contado dentro de la cuenta de práctica, donde no se puede apostar a la baja. Ahora lleva sus propias cuentas, como los otros dos, con las comisiones de un contrato perpetuo (0,05 % en vez de 0,8 %). La configuración antigua sigue en la tabla `bot_configs`. Si tenía compras en la cuenta de práctica, siguen allí con su límite de pérdida y ya no las cierra el bot.

## Qué habría pasado

De 200, de 2020 a 2025, abriendo en cualquier minuto y con costes de contrato perpetuo.

**Con sus 12 monedas, minuto a minuto**

| | Dos sentidos | Solo al alza | Peor bajada (dos sentidos) | Años que llega a perder la mitad (dos sentidos) | Último año, dos sentidos | Último año, solo al alza |
|---|---|---|---|---|---|---|
| x1 | 504 | 1.850 | 39 % | 0 % | 233 | 196 |
| x2 | 3.405 | 5.609 | 60 % | 3 % | 267 | 194 |
| x3 | 4.208 | 11.314 | 75 % | 13 % | 299 | 191 |
| x5 | 5.601 | 28.331 | 84 % | 23 % | 355 | 188 |
| x10 | 0 | 39.254 | 100 % | 100 % | 0 | 208 |

**Con monedas que nunca había usado, hora a hora**

| | Dos sentidos | Solo al alza | Peor bajada (dos sentidos) | Años que llega a perder la mitad (dos sentidos) | Último año, dos sentidos | Último año, solo al alza |
|---|---|---|---|---|---|---|
| x1 | 329 | 382 | 52 % | 2 % | 234 | 216 |
| x2 | 428 | 329 | 69 % | 12 % | 248 | 230 |
| x3 | 450 | 320 | 76 % | 22 % | 269 | 242 |
| x5 | 40 | 232 | 81 % | 19 % | 382 | 265 |
| x10 | 0 | 40 | 100 % | 100 % | 495 | 53 |

- **Con sus 12 monedas** gana menos en seis años que apostando solo al alza, y más en el último, cuando casi todo cayó.
- **Con las nuevas** sale parecido hasta x3, y también mejor el último año.
- **Las operaciones a la baja, sumadas, perdieron dinero** de 2020 a 2025 en todos los casos. En el último año ganaron en los dos grupos hasta x5.
- **A x10 lo pierde todo** en las dos primeras semanas de 2020, en los dos grupos.
- Acierta alrededor de 1 de cada 3.

Nada de esto demuestra que vaya a ganar. El último año ya se conocía al tomar la decisión, así que no sirve como prueba.

## Por qué el de prácticas puede ver lo contrario

El de prácticas mira velas de una hora y estos dos, velas de un día. Una criptomoneda puede llevar meses cayendo y estar subiendo desde ayer. Por eso uno puede estar al alza y los otros a la baja en la misma moneda.
