# ¿Sirven las reglas del bot para acciones y metales?

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

La persona quiere que los bots inviertan en casi todo: Nvidia, SpaceX, Wall Street, metales. Se empieza por el bot «objetivo grande»; los otros tres no cambian, para poder comparar.

## Protocolo, escrito antes de medir (24/12/2026)

**Qué se podría operar.** Kraken ofrece 184 acciones, fondos y metales en forma de token. Muchos casi no se negocian: para mover 1.500 dólares, la diferencia entre comprar y vender va del 0,01 % al 70 %. Solo valen los que tengan una diferencia pequeña en el momento de abrir.

**Datos.** Velas de un minuto de la bolsa de EE. UU. (de 08 a 24 UTC, de 2018 a marzo de 2026), agrupadas por horas y corregidas por desdoblamientos. Son las acciones de verdad, no los tokens, que existen desde 2025.

**Horario.** Las velas de 4 horas se hacen solo con días laborables de 08 a 24 UTC. Con la bolsa cerrada no se abre ni se cierra nada, y los saltos entre sesiones cuentan: si el precio abre pasado el límite, se cierra al precio de apertura.

**Costes.** Los mismos que en criptomonedas: 0,05 % de comisión y 0,075 % de deslizamiento por lado.

**Qué se compara,** con las reglas instaladas (x5 en 3 operaciones, 2 de prueba, repaso cada 4 horas), en 20 grupos al azar de 12 criptomonedas y 12 acciones o fondos:

1. Solo criptomonedas.
2. Solo acciones y fondos, con el S&P 500 en el papel de Bitcoin.
3. Todo junto, con una sola forma de entrar.
4. Todo junto, con una forma de entrar para cada mercado.

**Regla:** se adopta la opción 3 o la 4 (la que más llegue de las dos en 2021 y 2022) si desde 2024 no quita más de 2 llegadas de cada 100 frente a solo criptomonedas. Las cifras desde 2024 se publican salgan como salgan.

## Ampliación, escrita antes de medirla

Kraken solo da 720 velas de cada token, unos 120 días. No basta para que las acciones repasen 90 días como las criptomonedas, porque los indicadores necesitan antes más de 400 velas. Se miden dos salidas posibles hoy, con seis velas por día laborable, que es como llegan del token:

5. Criptomonedas con su repaso, y acciones siempre con la forma de partida.
6. Criptomonedas con su repaso, y acciones con la misma forma que las criptomonedas.

Se elige la que más llegue en 2021 y 2022, con la misma regla desde 2024.

## Resultados

De cada 100 intentos: llegan a 4.000 / se quedan en 50 o menos. Media de 20 grupos de 12 criptomonedas y 12 acciones o fondos.

| Qué opera | 2021 y 2022 (elige) | 2023 | Desde 2024 (comprueba) |
|---|---|---|---|
| 1. Solo criptomonedas | 15,7 / 84,1 | 4,6 / 89,4 | 8,8 / 87,4 |
| 2. Solo acciones y fondos | 0,5 / 55 | 1,7 / 27 | 5,9 / 52 |
| 3. Todo junto, una sola forma | 10,0 / 87,5 | 8,2 / 84 | 8,4 / 78 |
| 4. Todo junto, una forma por mercado | 10,7 / 88 | 10,6 / 80 | 8,3 / 84 |
| 5. Acciones siempre con la forma de partida | 9,6 / 87,8 | 10,9 / 82,6 | 7,0 / 82,2 |
| **6. Acciones con la forma de las criptomonedas (la instalada)** | 10,2 / 87,2 | 14,8 / 78,3 | 5,9 / 85,4 |

- **La opción 4 cumple la regla, pero hoy no se puede hacer.** Un repaso propio necesita unas 970 velas de días laborables y Kraken da unas 510.
- **La opción 6 gana a la 5 en 2021 y 2022, pero no pasa la comprobación:** desde 2024 quita 2,9 llegadas de cada 100, y el máximo escrito era 2. Cambiarla ahora por la 5, que sí pasa, sería elegir mirando los datos de comprobación.
- **Se instala la 6 porque la persona ha pedido que invierta en casi todo, no porque las pruebas lo recomienden.** Es dinero ficticio y lo que busca es que aprenda. Las cifras que enseña la aplicación son las de esta opción.
- Las diferencias entre las opciones 3 a 6 caben en el azar: los 20 grupos comparten años y muchas acciones.
- Las acciones solas casi nunca llegan, porque se mueven menos, y también se arruinan menos.

## Cómo queda

- 20 tokens: S&P 500, Nasdaq 100, oro, Nvidia, SpaceX, Apple, Microsoft, Alphabet, Amazon, Meta, Tesla, AMD, Intel, Sandisk, SK Hynix, Strategy, Coinbase, Robinhood, Circle y Anthropic. Son los que se negocian con poca diferencia entre compra y venta. Anthropic empezó en noviembre y no se valora hasta que tenga historia suficiente.
- Antes de abrir mira el libro: si cruzarlo cuesta más del 0,15 %, no abre.
- Comisión del 0,08 % por lado en ellos, más que la de las pruebas (0,05 %), y deslizamiento de 0,05 % más la diferencia real del libro.
- Con la bolsa cerrada no abre ni cierra. Si al abrir el precio ya ha pasado su límite, cierra al precio que haya y puede perder más de lo previsto. Los fines de semana no decide sobre ellos, aunque Kraken los deje operar.
- Comparten los 3 huecos normales y los 2 de prueba con las criptomonedas.
- Los precios de las pruebas son de las acciones de verdad, sin la madrugada, y no de los tokens. Meta, Coinbase, Robinhood, Sandisk, Circle, SK Hynix, SpaceX y Anthropic no estaban en ellas, por no tener historia desde 2020 con su nombre de hoy.

## Lo que falta

Cuando haya velas guardadas suficientes, darles su propio repaso (opción 4). Kraken no las da hacia atrás: la aplicación las va guardando.
