# Bot «estilo MetaTrader»: protocolo escrito antes de medir (24/12/2026)

La persona quiere lo mismo que ve en los vídeos: 4 o 5 operaciones enormes, unos segundos o minutos, y 4.000 en la cuenta. Es un sexto bot, con 500 ficticios propios. No toca los otros cinco. No existe ninguna vía hacia dinero real.

**Un intento** empieza con 500 y acaba al llegar a 4.000 o al quedarse con 50 o menos. Entonces empieza otro.

**Referencia.** En un juego justo y sin costes, llegar a 4.000 desde 500 antes de perderlo sale como mucho 12,5 veces de cada 100. Con costes, menos.

**Reglas fijas.** Entra cuando un activo da un arreón: el último minuto se mueve bastante más de lo normal. Todas las operaciones de una jugada son del mismo activo y dirección, y usan el 95 % del dinero como garantía. El bróker lo cierra todo si queda la mitad de la garantía. Cierra también al llegar a 4.000, en su objetivo o por tiempo.

**Lo que se prueba, y nada más (48 formas), con x500:**
- Las 5 operaciones de golpe, o una y va añadiendo hasta 5 con lo que gana.
- A favor del arreón o en contra.
- Arreón de 3 o de 4,5 veces lo normal.
- Objetivo de la jugada: 1, 3 o 10 veces la distancia hasta el cierre forzoso.
- 15 o 60 minutos como mucho.

**Datos, segundo a segundo.** Criptomonedas (BTC, ETH, SOL; Binance): 40 días al azar de 2025 para elegir y 40 de 2026 para comprobar. Euro, libra, dólar australiano y oro (Dukascopy): noviembre a enero para elegir y febrero a mayo para comprobar.

**Se elige** la forma con más intentos que llegan a 4.000, media de los dos grupos en los datos de elegir. En los de comprobar se miran esa forma y todos los niveles (x50, x100, x200 y x500), sin cambiar nada.

**Costes supuestos, ida y vuelta:** euro 0,009 %, libra 0,011 %, dólar australiano 0,017 %, oro 0,010 %, Bitcoin 0,02 %, Ethereum 0,03 %, Solana 0,06 %. O lo que haya de verdad entre compra y venta, si es más. Más 0,001 % de deslizamiento por lado.

# Resultados (24/12/2026)

**Forma elegida:** empieza con una operación y va añadiendo hasta 5 con lo que gana, a favor del arreón, objetivo de 10 veces la distancia al cierre forzoso y una hora como mucho. Fue la primera de las 48, con arreones de 4,5 veces lo normal: 7,1 % de media en los datos de elegir. Con los no vistos llegó a 4.000 el 5,7 % en criptomonedas y el 3,3 % en divisas y oro.

**Cambio respecto al protocolo.** Se instala con arreones de **3**, no de 4,5. La persona quiere que opere mucho y verlo en segundos: con 3 hace unas 173 operaciones al día y con 4,5 unas 49. En los datos de elegir, esa forma quedó más abajo (4,1 %).

**Tal como se instala**, con Bitcoin, Ethereum y Solana a la vez, 40 días de 2026 no vistos:

| Nivel | Intentos | Llegan a 4.000 | Doblan en algún momento | Duran (la mitad) | Quedan de cada 500, de media |
|---|---|---|---|---|---|
| x500 | 762 | 3,9 % | 27 % | 45 min | 206 |
| x200 | 260 | 6,9 % | 32 % | 2,8 h | 326 |
| x100 | 93 | 7,5 % | 32 % | 8,2 h | 344 |
| x50 | 20 | 0 % | 40 % | 39 h | 40 |

En euro, libra, dólar australiano y oro, de febrero a mayo, con x500: 4,0 % de 1.063 intentos, y quedan 202 de cada 500. De los que llegan con x500 en criptomonedas, la mitad lo hace en unos 4 minutos: **eso es lo que enseñan los vídeos**. Los otros 96 no se enseñan.

**Pierde dinero con todos los niveles.** El principal motivo es el coste: con x500, abrir y cerrar cuesta cerca del 10 % de la cuenta en Bitcoin.

## Qué no mide

- Los costes son supuestos. No hay retrasos, rechazos ni saltos de precio como en un bróker real, que lo empeorarían.
- En las divisas y el oro se midió cada activo por separado. El bot los mira todos a la vez y juega con el primero que se mueve.
- Los precios de la prueba son de Binance y Dukascopy, y el bot usa los de Kraken.
- Con x50 y x100 hay pocos intentos para fiarse del porcentaje.
