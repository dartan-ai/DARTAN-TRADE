# Subidas y bajadas fuertes: protocolo y resultados

## Protocolo, escrito antes de ver ningún resultado (23/12/2026)

**Dos preguntas distintas.** Qué suele pasar después de un movimiento fuerte, que sirve para explicar los avisos. Y si operarlo da dinero después de costes, que decide si llega al bot. No se persigue ninguna cifra: si nada pasa, quedan solo como avisos informativos.

**Qué es un movimiento fuerte.** Se revisa al cerrar cada hora. El precio ha cambiado en 24 horas al menos el triple de lo normal en esa moneda, y al menos un 5 %. Lo normal es la mediana del cambio en 24 horas durante los 25 días anteriores. A partir de seis veces lo normal es «muy fuerte». El volumen es alto si dobla el normal. Si la condición ya se cumplía en las 24 horas anteriores, es el mismo movimiento y no se cuenta otra vez. El código es `backend/app/moves/rules.py`, el mismo para el estudio y la aplicación.

**Datos.** Velas de 1 hora de Binance de todos los pares contra USDT, incluidos los retirados. Una moneda cuenta cuando negocia más de 1 millón de dólares al día (mediana de los 25 días anteriores). Se excluyen monedas estables, apalancadas, fiduciarias, oro y envueltas. Una interrupción de más de 3 días, o una apertura a más del triple o menos de un tercio del cierre anterior, corta la serie. Si una moneda deja de cotizar, se cierra al último precio.

- **Selección:** del 01/01/2020 al 31/12/2023.
- **Confirmación:** del 01/01/2024 al 22/12/2026. No se mira hasta haber elegido con la selección.

**Qué suele pasar después.** Desde la apertura de la hora siguiente al aviso, a 24 horas y a 7 días: cuántas veces el precio acaba más alto, resultado típico (mediana), uno de cada diez peores y mejores. Se separa por sentido, tamaño y volumen, y se compara con un momento cualquiera de las mismas monedas. La aplicación mostrará la confirmación, no la selección.

**Reglas que se prueban.** Diez, y ninguna más:

| | Después de | Operación | Se cierra |
|---|---|---|---|
| R1, R2 | Subida fuerte | Comprar (seguirla) | 24 horas, 7 días |
| R3, R4 | Bajada fuerte | Comprar (esperar un rebote) | 24 horas, 7 días |
| R5, R6 | Subida fuerte | Apostar a la baja | 24 horas, 7 días |
| R7, R8 | Bajada fuerte | Apostar a la baja (seguirla) | 24 horas, 7 días |
| R9, R10 | Las dos | Lo que diga una IA | 24 horas, 7 días |

- **Entrada:** en la apertura de la hora siguiente al aviso.
- **Límite de pérdida:** a tres veces el cambio normal de esa moneda, entre el 5 % y el 30 %. Si abre más allá, se cierra en la apertura.
- **La IA** (gradient boosting) prevé el resultado a partir del tamaño, el sentido, el volumen, el cambio de 1 hora, 7 y 25 días, lo normal en esa moneda, el cambio de Bitcoin en 24 horas y 7 días y cuántas monedas se mueven igual. Aprende cada 90 días, solo con resultados terminados. Opera si espera más del doble de los costes.
- **Dinero:** 200 dólares, como máximo 5 operaciones a la vez con un 20 % cada una, sin apalancamiento. Si hay más avisos que huecos, primero la moneda con más volumen.
- **Costes:** comisión del 0,80 % y 0,20 % de spread y deslizamiento, por cada compra y cada venta. Es más que en el bot (0,075 %), porque en plena subida se compra peor. A la baja, además, el 0,02 % cada 4 horas y otro 0,02 % al abrir.

**Regla para aceptar.** Se rehace cada periodo 5.000 veces mezclando bloques de 30 días de la curva diaria.

1. Pasa la selección si acaba ganando en al menos el 80 % de las mezclas.
2. Se acepta si, en la confirmación, acaba ganando en al menos el 95 % de las mezclas. Si pasan varias, el listón sube a 1 − 5 % / número de reglas que llegan ahí. Además, la peor bajada tiene que ser menor del 50 %.
3. Si alguna se acepta, se mide junto al bot actual antes de llevarla, solo a Paper Trading.
