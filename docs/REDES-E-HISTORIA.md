# Redes sociales y más historia: protocolo y resultados

## Protocolo, escrito antes de ver ningún resultado (23/12/2026)

**Preguntas.** ¿Ayuda a la IA o al [bot](BOT.md) leer lo que comenta la gente? ¿Y aprender de más años? Si nada pasa la prueba, el bot se queda como está y lo leído sirve solo como información.

### Datos

- **Comentarios:** historias y comentarios de Hacker News que mencionan criptomonedas, desde 2011 ([copia diaria](https://huggingface.co/datasets/adhikasp/hackernews), licencia ODC-By). Es la única red encontrada con archivo completo y licencia abierta. Su público es técnico y más bien escéptico: no representa a X, Reddit ni Telegram.
- **Noticias:** titulares cripto con fecha, de 2012 a julio de 2026 ([datos](https://huggingface.co/datasets/HiyawErtiro/bitcoin-news-sentiments-latest), licencia MIT). Los etiquetó un modelo en 2026, que ya sabía lo que pasó después. Para limitarlo, cada año se valora con un clasificador que solo ha visto etiquetas de años anteriores.
- **Precios:** las 618 series diarias de Binance de [BOT-MEJORAS.md](BOT-MEJORAS.md), con sus mismos cortes, grupos, fechas y costes.
- **Índice de miedo y codicia** (alternative.me, desde 2018): se usa si se puede consultar. Mezcla redes, volatilidad y volumen.

Medidas diarias, solo con lo publicado hasta el cierre UTC de ese día y para comprar en la apertura siguiente:

- **Atención:** parte de los comentarios que habla de criptomonedas, en 7 días.
- **Tono de las redes:** media de 7 días del optimismo que expresa cada comentario sobre la tecnología de la que habla, en los que tratan de finanzas o criptomonedas. Las valoraciones son [públicas](https://huggingface.co/datasets/adhikasp/hackernews-annotation) (ODC-By) y las hizo una IA comentario a comentario, sin preguntarle por el precio.
- **Tono de las noticias:** media de 7 días del clasificador anterior.

Cada una se compara con sus propios 365 días anteriores. No se usan los votos de los comentarios, porque se conocen más tarde.

### Prueba 1: ¿predice mejor?

De 2020 al 22/12/2025, reentrenando cada 30 días solo con el pasado. Se comparan los errores por bloques de 14 días, con un margen del 99 % ajustado por el número de comparaciones.

- **Cuánto se moverá** cada una de las 12 en 7 días. Referencia: el modelo HAR actual con toda la historia de esa moneda. Alternativas: con redes y noticias; aprendiendo de todas las monedas a la vez; solo con los 3 últimos años; y solo con 720 días, que es lo que de verdad usa la aplicación porque Kraken no da más.
- **Hacia dónde irá** en 7 días. Referencia: la frecuencia histórica de subidas. Alternativa: regresión logística con redes y noticias.
- **Quién va delante.** Solo descriptivo: si la atención y el tono cambian antes o después que el precio.

### Prueba 2: ¿gana más el bot?

Ocho cambios, uno a uno contra el bot actual (con el límite del 35 % por moneda). No se añadirá ninguno después de ver los resultados.

| | Cambio |
|---|---|
| R1 | No compra si el tono de las redes está en su peor quinta parte del último año |
| R2 | No compra si la atención está en su quinta parte más alta (posible euforia) |
| R3 | No compra si el tono de las noticias está en su peor quinta parte |
| R4 | La previsión que fija el límite de pérdida y el tamaño usa también redes y noticias |
| R5 | Esa previsión aprende de todas las monedas a la vez |
| R6 | Esa previsión aprende solo de los 3 últimos años |
| R7 | Una IA (gradient boosting) con precio, redes y noticias veta las compras cuya ganancia esperada a 28 días no cubre las comisiones |
| R8 | No compra si el índice de miedo y codicia está en su quinta parte más alta |

**Se acepta** con la misma regla de BOT-MEJORAS.md: el Sharpe mejora en al menos el 80 % de las mezclas con las 12 del bot, sin empeorar la peor bajada más de 2 puntos, y en al menos el 95 % con las que nunca ha usado (1 − 5 % / número de cambios que lleguen ahí). El último año se informa, pero no decide.

Estos dos grupos ya se usaron para probar otros diez cambios. Un aprobado justo valdría menos de lo que parece.

**Cambio anterior a cualquier resultado.** La primera versión de este protocolo medía el tono con VADER, un diccionario de palabras. Antes de mirar ningún precio se leyeron 106 comentarios uno a uno (los leyó Claude, sin ver lo que decía cada método): VADER acierta el signo en el 44 % de los que opinan, menos que una moneda, y el clasificador de titulares de la aplicación en el 57 %. La valoración pública acierta el 85 % en los 69 que la tenían descargada, con una correlación de 0,72. Por eso se cambia.
