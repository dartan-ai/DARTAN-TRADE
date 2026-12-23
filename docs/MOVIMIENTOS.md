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

## Resultados

El protocolo se guardó en el repositorio antes de medir (commit `4d1ff65`). Se encontraron unos 110.000 movimientos fuertes en 714 series de precios.

**Ninguna de las diez reglas pasa la selección.** No llega nada al bot: los movimientos fuertes quedan solo como avisos informativos. Las reglas no se midieron en el periodo de confirmación, así que sigue sin usarse para elegir reglas de este tipo.

### Operarlos, de 2020 a 2023, empezando con 200

| | Operaciones | Ganan | Media por operación | Acaba en | Mezclas que ganan | ¿Pasa? |
|---|---|---|---|---|---|---|
| R1 Comprar tras una subida, 24 horas | 610 | 31 % | −1,60 % | 25 | 0,0 % | No |
| R2 Comprar tras una subida, 7 días | 745 | 32 % | −0,69 % | 24 | 16,6 % | No |
| R3 Comprar tras una bajada, 24 horas | 1.027 | 46 % | −0,78 % | 25 | 0,6 % | No |
| R4 Comprar tras una bajada, 7 días | 823 | 37 % | −0,34 % | 24 | 12,9 % | No |
| R5 A la baja tras una subida, 24 horas | 413 | 33 % | −2,44 % | 25 | 0,0 % | No |
| R6 A la baja tras una subida, 7 días | 243 | 24 % | −4,18 % | 24 | 0,2 % | No |
| R7 A la baja tras una bajada, 24 horas | 320 | 21 % | −2,99 % | 25 | 0,2 % | No |
| R8 A la baja tras una bajada, 7 días | 251 | 29 % | −3,70 % | 25 | 0,7 % | No |
| R9 IA, 24 horas | 1.013 | 45 % | −0,75 % | 25 | 4,4 % | No |
| R10 IA, 7 días | 587 | 35 % | −1,07 % | 23 | 8,4 % | No |

- Todas se paran cerca de 25 porque ya no llegan al mínimo de 5 dólares por operación. Esa cifra indica dónde se quedaron sin dinero para operar, no cuál perdió menos.
- Lo que más se acercó a tener sentido fue comprar tras una bajada: de 2020 a 2023 el precio estaba más alto un día después en el 58 % de los casos, con una subida típica del 1,1 %. Comprar y vender cuesta alrededor del 2 %. Y de 2024 a 2026 ese rebote desapareció (50 %).
- La IA perdió igual que las reglas sencillas.

### Qué suele pasar después, de 2024 a 2026

Es lo que muestra la aplicación. «Más alto» es la parte de los casos en los que el precio había subido desde la hora siguiente al aviso. «Uno de cada diez» es el resultado que el 10 % peor no alcanzó.

| | Casos | Más alto a 24 h | Típico | Uno de cada diez | Más alto a 7 días | Típico | Uno de cada diez | Más alto a 24 h, 2020 a 2023 |
|---|---|---|---|---|---|---|---|---|
| Subida fuerte | 25.256 | 43 % | −0,9 % | −8 % | 42 % | −2,3 % | −19 % | 41 % |
| Subida muy fuerte | 753 | 31 % | −4,9 % | −17 % | 34 % | −6,6 % | −28 % | 24 % |
| Bajada fuerte | 28.633 | 50 % | 0,0 % | −8 % | 43 % | −2,3 % | −18 % | 58 % |
| Bajada muy fuerte | 814 | 47 % | −0,5 % | −10 % | 41 % | −3,6 % | −22 % | 47 % |
| Momento cualquiera | 275.383 | 47 % | −0,3 % | −6 % | 42 % | −2,1 % | −17 % | 49 % |

- **Subida muy fuerte (seis veces lo normal o más):** es el único caso claramente distinto de un momento cualquiera, y es malo para quien compra. Se repite en los dos periodos.
- **Subida fuerte:** algo peor que un momento cualquiera al día siguiente, e igual a los 7 días.
- **Bajadas:** no anuncian ni un rebote ni más caídas.
- **Volumen alto:** tras una subida, el resultado fue peor que con volumen normal (38 % frente a 45 % a las 24 horas). No confirma que la subida vaya a seguir.

## Límites de estas cifras

- Las criptomonedas se mueven juntas: 25.000 casos no son 25.000 pruebas independientes. Mezclando semanas enteras, el 31 % de las subidas muy fuertes queda entre el 23 % y el 40 %, y el 47 % de las bajadas muy fuertes, entre el 35 % y el 61 %.
- Los casos son de unas 570 criptomonedas, muchas pequeñas. Las grandes pueden comportarse de otra forma.
- El histórico es de Binance contra USDT y la aplicación usa Kraken contra dólar. Faltan 2 pares con nombre en caracteres chinos y los retirados antes de noviembre de 2019.
- Se mira el cierre de cada hora. Un movimiento que ocurre y se deshace dentro de la misma hora no se detecta.

## En la aplicación

`backend/app/moves` revisa cada hora la lista de la persona y las 12 criptomonedas del bot, con las mismas reglas del estudio. No compra ni vende.

- **Avisos:** uno por hora y sentido como mucho, aunque se muevan varias. Tras un aviso, los del mismo sentido esperan 12 horas, salvo que alguno sea muy fuerte. Con las 12 del bot, de 2024 a 2026 habrían sido unos 22 al mes. La pantalla **Movimientos fuertes** los muestra todos.
- **Causa:** no se afirma ninguna. Se enseñan el volumen, si se mueven otras a la vez y los titulares sobre esa criptomoneda desde 24 horas antes.
- **Diferencia con las anomalías de Análisis con IA:** aquellas se calculan al pedir un análisis de un activo y señalan velas raras, sin sentido de subida o bajada. Estas se vigilan solas y se comparan con casos parecidos.
