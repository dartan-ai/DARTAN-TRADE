# Bot «objetivo grande»: protocolo y resultados

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

La persona quiere un bot que intente ganar sumas grandes, como pasar de 500 a 4.000. Es un cuarto bot, con 500 ficticios propios, aparte de los otros tres.

## Protocolo, escrito antes de medir (24/12/2026)

**Qué se cuenta.** Un intento empieza con 500 y acaba al llegar a 4.000, al quedarse en 50 o menos (perdido casi todo) o al cabo de un año. Se empieza un intento cada tres días.

**Referencia.** En un juego justo y sin costes, multiplicar por 8 antes de perderlo todo sale como mucho 12,5 veces de cada 100. Para superarlo hace falta acertar más de lo que cuesta operar.

**Formas (72):** velas de 1 hora, 4 horas o 1 día; dinero movido en total de 2, 3, 5 o 10 veces lo que tiene; repartido en 1, 3 o 5 operaciones; límite de pérdida a 1 o a 2,5 veces el movimiento previsto. Las condiciones son las cuatro de los otros bots, en los dos sentidos.

**Costes:** 0,05 % de comisión y 0,075 % de deslizamiento por lado (0,15 % si salta el límite), 0,03 % diario en las operaciones al alza y liquidación si queda menos del 5 % de lo movido.

**Datos:** hora a hora. Dos grupos: las 12 del bot y otras 12 (ATOM, ETC, XLM, BCH, VET, ALGO, NEO, IOTA, XTZ, ZEC, DASH y THETA).

**Elección:** la forma que más veces llega a 4.000, de media en los dos grupos, con intentos empezados de 2020 a 2022. Las cifras que se darán son las de los intentos empezados desde 2024, que no se usan para elegir.

**Aprender cuándo entrar:** cada semana el bot repasa los últimos 90 días con varias formas de entrar. Elige la mejor en los primeros 60 y solo la adopta si también gana a la suya en los últimos 30. Se compara con no cambiar nunca. Si aprender así no mejora desde 2024, se dirá.

### Ampliación, escrita después de la primera medida

Con solo dos grupos, los resultados cambian muchísimo según el grupo y el año: la misma forma llega 60 veces de cada 100 en un grupo y 5 en otro. Dos grupos no bastan para elegir, así que se repite con 20 grupos de 12 monedas al azar (semilla 1) entre las que ya cotizaban antes de 2021. Misma regla: se elige con intentos empezados de 2020 a 2022 y se comprueba con los empezados desde 2024. Aprender se compara en esos mismos grupos, con velas de 4 horas, que es lo que el bot podrá descargar.

**Corrección al ver los primeros números:** la previsión con velas de 1 día necesita más de un año de historia, así que hasta marzo de 2021 esas formas no podían operar y sus intentos arrancaban todos a la vez. Se repite la elección con intentos empezados desde abril de 2021 para todas las formas.

**Aprender, con la forma elegida:** 18 maneras de entrar (2, 3 o 4 condiciones; las dos direcciones, solo al alza o solo a la baja; con o sin mirar a Bitcoin). Dos tamaños de memoria: 60+30 días y 270+90 días. Se elige uno con los intentos de 2021 y 2022 y se comprueba desde 2024.

**Apuestas de prueba (escrito antes de medirlas).** Con la forma elegida abre una operación cada tres o cuatro días. La persona quiere que pruebe más y aprenda, aunque pierda. Se mide añadir hasta 2 operaciones extra, de una cuarta parte, la mitad o el tamaño entero de las normales, en monedas que cumplan 3 condiciones en cualquier dirección aunque su forma actual no las pida. Se adopta la mayor que no quite más de 2 llegadas de cada 100 en 2021 y 2022, y se comprueba desde 2024.

## Resultados

De cada 100 intentos: llegan a 4.000 / se quedan en 50 o menos. Media de 20 grupos de 12 monedas.

| Forma | 2021 y 2022 (elige) | 2023 | 2024 y 2025 (comprueba) |
|---|---|---|---|
| 4 h, x5 en 3 operaciones, límite a 2,5 veces, sin aprender | 19 / 75 | 16 / 75 | 6 / 86 |
| La misma, con repaso diario | 19 / 75 | 10 / 79 | 9 / 62 |
| Con repaso diario y 2 apuestas de prueba a 1/4 | 19 / 77 | 8 / 79 | 10 / 73 |
| **Con repaso diario y 2 apuestas de prueba a 1/2** | 17 / 81 | 8 / 88 | 10 / 82 |
| Con 2 apuestas de prueba a tamaño entero | 13 / 87 | 6 / 94 | 10 / 90 |

- **Ninguna forma es buena.** Ninguna supera desde 2024 el 12,5 de un juego justo sin costes, salvo una de velas de 1 hora (13 / 70) que en 2021 y 2022 daba 13,5 y en 2023 solo 4. No se eligió porque eso solo se sabe mirando los datos de comprobación.
- **Aprender ayuda poco y no siempre.** Desde 2024 llega más y pierde menos que sin aprender; en 2023 fue al revés. El repaso se probó cada 1, 3, 7 y 14 días: se eligió el diario con los datos de 2021 y 2022, casi empatado con el de 14.
- **Las apuestas de prueba no mejoran el resultado.** Doblan las operaciones (de 0,3 a 0,5 al día) y suben las veces que lo pierde casi todo. Están porque la persona quiere que pruebe y aprenda, aunque pierda, y es dinero ficticio.
- Los que llegan tardan unos 65 días y los que lo pierden casi todo, unos 100 (mediana desde 2024).
- Los intentos se solapan y las monedas se mueven juntas, así que hay mucha menos información de la que sugieren miles de intentos.
- La lista de monedas incluye algunas desaparecidas, pero no todas. Las pequeñas tendrían más deslizamiento del que se cobra aquí.

## Cómo queda el bot

- 500 ficticios propios. Mira el mercado cuando cierra cada vela de 4 horas y vigila los límites cada 2 segundos.
- Hasta 3 operaciones normales, cada una de 1,67 veces lo que tiene, y hasta 2 de prueba a la mitad. Sin tope de pérdida diaria.
- Al cerrar cada vela de 4 horas repasa sus 18 formas de entrar (`backend/app/bot/ways.py`, comprobado igual que el simulador de las pruebas).
- Con 50 o menos, o si se liquida, empieza otro intento y conserva lo aprendido. Al llegar a 4.000 cierra todo y se para.
- Tras cada operación cerrada apunta una línea y dice si cambia algo. Sus propias operaciones se guardan y se enseñan; el cambio de forma lo decide el repaso, que tiene muchos más datos.

## Para juntar los cuatro bots más adelante

Los cuatro guardan ya lo mismo de cada operación: condiciones al entrar, previsión, impulso, tamaño, dirección, apalancamiento, comisiones, intereses, resultado y motivo de cierre. Las operaciones de los dos bots diarios abiertas antes de esta versión no tienen las condiciones.

## Repaso cada 4 horas (24/12/2026, escrito antes de medirlo)

La persona pide que repase lo aprendido cada 4 u 8 horas. Se mide con los mismos 20 grupos cada 4, 8 y 24 horas, y con una condición más para no cambiar por pocas operaciones: que la forma nueva haya hecho al menos 10 en los 60 días y 5 en los 30. Se usa el de 4 horas porque lo ha pedido; la condición se queda si en 2021 y 2022 no quita más de 2 llegadas de cada 100.

Llegan a 4.000 / se quedan en 50 o menos, de cada 100, siempre con las apuestas de prueba:

| Repaso | 2021 y 2022 | 2023 | 2024 y 2025 |
|---|---|---|---|
| Cada 4 horas | 17 / 83 | 6 / 88 | 10 / 84 |
| **Cada 4 horas, con operaciones suficientes (la instalada)** | 16 / 84 | 5 / 89 | 8 / 87 |
| Cada 8 horas | 17 / 83 | 9 / 86 | 11 / 85 |
| Cada 8 horas, con operaciones suficientes | 16 / 84 | 6 / 90 | 9 / 85 |
| Cada 24 horas | 14 / 86 | 9 / 87 | 10 / 83 |
| Cada 24 horas, con operaciones suficientes | 16 / 84 | 6 / 92 | 10 / 84 |

Repasar más a menudo no mejora ni empeora de forma clara: las diferencias caben en el azar. La condición de operaciones suficientes tampoco mejora; se queda porque cumple la regla escrita arriba y evita cambios por muy pocos casos. Las cifras cambian algo respecto a la tabla anterior porque los repasos no caen a la misma hora.
