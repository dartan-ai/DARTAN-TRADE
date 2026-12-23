# Bot que mira el mercado cada minuto: protocolo y resultados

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
