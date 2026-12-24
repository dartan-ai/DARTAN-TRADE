# Bot de prácticas

> **Desde el 24/12/2026 los bots ya no operan así.** Las reglas actuales están en [BOT-CAMBIO-DE-ESTRATEGIA.md](BOT-CAMBIO-DE-ESTRATEGIA.md). Esto se conserva como historial.

Un tercer bot con sus propios 200 ficticios. Opera a menudo y en las dos direcciones para coger experiencia. **No está pensado para ganar: en las pruebas, el último año perdió casi la mitad.** Los otros dos bots no cambian.

## Qué hace

- Cada hora, al cerrar la vela, lee las 12 criptomonedas con las mismas cuatro condiciones de los otros bots, pero en velas de una hora y también al revés, para las bajadas.
- Abre con 3 o más: al alza si sube, a la baja si baja. Cierra con 1 o ninguna, o si salta el límite de pérdida.
- Apuestas pequeñas: hasta un 12 % de su dinero, cinco a la vez, sin apalancar. Riesgo del 2 % que baja al 1 % si gana.
- Paga un 0,05 % al abrir y al cerrar, como un contrato perpetuo. Al alza paga además un 0,03 % diario; a la baja no se le cobra ni se le paga.
- Nace encendido para quien ya tenía cuenta (migración 0008), porque la persona pidió que empezara ya.

## Su cuaderno

Cada operación guarda las condiciones que vio, la previsión de la IA, el impulso, por qué abrió y cómo acabó. La pantalla resume el resultado por dirección, por lo claro que lo veía y por moneda. Al empezar de nuevo, el cuaderno se conserva.

**Aprende cuánto apostar**, no cuándo entrar: [BOT-APRENDE.md](BOT-APRENDE.md). Las cifras de abajo son con apuesta fija.

## Qué habría pasado

Con precios de Binance, hora a hora, las 12 monedas y 200 de partida:

| | Último año | 2020 a 2025 |
|---|---|---|
| Acaba con | 112 | 618 |
| Peor bajada | 54 % | 48 % |
| Operaciones al día | 2,7 | 2,5 |
| Aciertos | 20 % | 26 % |
| Comisiones | 18 | 455 |
| Al alza / a la baja | −60 / −29 | +891 / −473 |

- La ganancia de 2020 a 2025 viene de las compras. Las 12 monedas se eligieron sabiendo que hoy son grandes, y eso la hincha.
- También se probó con velas de 15 minutos (acaba en 83 en el último año y en 83 de 2020 a 2025) y de 4 horas (219 y 892, con 0,6 operaciones al día). Se eligió una hora porque la de 4 horas opera poco para practicar y la de 15 minutos pierde en los dos periodos. Es una elección hecha mirando los resultados, no una prueba limpia.
- La prueba no incluye el coste diario de mantener las operaciones al alza.
