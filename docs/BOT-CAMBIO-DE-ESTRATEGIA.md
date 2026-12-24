# Cambiar cómo operan los cinco bots: protocolo escrito antes de medir (24/12/2026)

> Reglas sustituidas el mismo día por las de [BOT-MAS-ACTIVOS.md](BOT-MAS-ACTIVOS.md), a petición de la persona. Estas pruebas siguen valiendo para las reglas de antes.

La persona pide que los bots dejen de operar como antes. Todo sigue siendo ficticio. Se busca algo distinto de lo ya probado: hasta ahora casi todo eran entradas rápidas de «3 de 4 condiciones», con mucho apalancamiento o muchas operaciones.

**Estrategias, y ninguna más:**
- **Instalada (diaria):** 3 de 4 condiciones en velas de un día, las dos direcciones, si Bitcoin acompaña.
- **Comprar y mantener**, a partes iguales. Es la vara de medir.
- **Tendencia combinada, solo al alza.** Nueve ventanas a la vez (5, 10, 20, 30, 60, 90, 150, 250 y 360 días). Cada una compra al superar el máximo de su ventana y vende al perder un límite que sube con el centro del canal. La apuesta es la parte de ventanas que dicen «sube», entre lo que se mueve el activo. Es la regla de Zarattini, Pagani y Barbon, «Catching Crypto Trends» (2025), con sus ventanas, sin buscar otras mejores.
- **Tendencia combinada, las dos direcciones.**
- **Las 3 más fuertes:** las tres con más subida en 28 días, si han subido y Bitcoin está sobre su media de 100 días. Se revisa cada semana.
- **Las más fuertes contra las más débiles:** compra 3 y vende 3, sin depender de si el mercado sube.
- **Tendencia combinada en acciones, fondos y oro**, y mezcla a medias con la de criptomonedas.

Todas con el mismo riesgo buscado (25 % al año), tope de 1 vez el dinero, y solo se ajusta una posición si cambia más de una quinta parte. Decide con el cierre del día y opera al abrir el siguiente. Costes por lado: 0,125 % en criptomonedas y 0,155 % en acciones, más 0,03 % al día en lo comprado.

**Datos.** 20 grupos de 12 criptomonedas entre 103 (con las que desaparecieron), y 20 grupos de 12 acciones y fondos. **Elige** 2021-2023. **Comprueba** 2024-2025 y 2026. Estos periodos ya se habían mirado con otras estrategias, no con estas.

**Se instala** la que tenga la mejor ganancia por unidad de riesgo (Sharpe) al elegir, si después de costes gana en 2024-2025 y en 2026 y también supera a la instalada en los dos. Si ninguna pasa entera, se instala la mejor igualmente, porque la persona ha pedido cambiar, y se dice que no ha pasado.

## Añadido antes de medirlo (24/12/2026, después de ver la primera tabla)

- **A cualquier hora.** Las dos mejores de criptomonedas, decidiendo cada hora en vez de una vez al día, con las mismas ventanas en días. Si gana al menos lo mismo en 2021-2023, se usa, porque la persona quiere que operen en cualquier momento.
- **Cuánto arriesgar para llegar a 4.000.** Las mismas estrategias multiplicadas por 1, 2, 3, 4 y 6, en cuentas de un año empezadas cada 6 días.
- **IA operando.** Entra si espera ganar más de 0, 0,5 o 1 %. El umbral se elige en 2021-2023.
- **Oro y divisas.** Tendencia combinada con sus fondos cotizados (GLD, FXE, FXB, FXY), en vez de operaciones de minutos.
- **Comprobar que la IA aporta algo.** Entre medio y medio: la misma cuenta (5 operaciones a la vez) con las reglas de siempre en vez de la IA, y con la IA barajada, que elige las mismas ocasiones al azar.
- **La IA en cualquier momento.** Las mismas cuentas decidiendo cada hora con la vela a medias, entrando solo en ocasiones nuevas o en cualquiera que siga cumpliendo. Se elige por 2021-2023.
- **Tal como operarían en la aplicación.** Tendencia combinada con canales de cierres de 4 horas y precio de cada hora, compras desde 5 dólares y 500 de salida, con riesgo buscado del 25 % y del 50 % (tope: su propio dinero). «Las 3 más fuertes» moviendo hasta 2 veces, saliendo cuando Bitcoin pierde su media, con y sin límite de pérdida del 35 %. Oro y bolsa a medias.
- **IA en cualquier momento, con más exigencia.** Cinco variantes para no entrar en falsos arranques: esperar ganar más de 0,5 o 1 %, que la ocasión dure 2 o 4 horas, o que la vela anterior ya la confirme. Se elige por 2021-2023, moviendo 2 veces el dinero, y se mira también x1 y x3.
- **Cuántas a la vez.** Con la variante elegida («que dure 4 horas»), 3, 5 u 8 operaciones a la vez, para que dos bots con el mismo riesgo no sean copias. Y sin salir por señal hasta el cierre o saliendo en cualquier momento si la señal lleva 4 horas perdida.

# Resultados (24/12/2026)

Cuentas de 500 que duran un año o hasta donde hay precios, con todos los costes. Las cifras de 2026 son de cuentas más cortas. Los tres números son siempre 2021-2023 | 2024-2025 | 2026.

**¿Aporta algo la IA?** Sin apalancar y con 5 operaciones a la vez, la cuenta de en medio acaba así:

| Quién elige | 2021-2023 | 2024-2025 | 2026 |
|---|---|---|---|
| La IA | 624 | 565 | 629 |
| Las reglas de antes (3 de 4, si Bitcoin acompaña) | 601 | 463 | 646 |
| La IA barajada | 511 | 451 | 553 |
| Al azar | 519 | 437 | 532 |

Con otras tres semillas, y volviéndola a entrenar una vez al año, sigue ganando en los tres periodos con x1 y x2. Con x3 se queda alrededor de cero en 2021-2023. Operación a operación, la IA y las reglas de antes son casi iguales: la diferencia aparece en la cuenta entera.

**En cualquier momento.** Decidir con la vela a medias y sin esperar empeora (x2: 480-544 | 445-511 | 780). Si la ocasión tiene que aguantar 4 horas, se recupera (x2: 626 | 538 | 906). Saliendo también en cualquier momento cuando la señal lleva 4 horas perdida: x1, 650 | 594 | 680. Es lo instalado.

**Los bots de la IA**, en 6.600 cuentas:

| Bot | Cuenta de en medio | Pierden dinero, de cada 100 | Llegan a 4.000, de cada 100 |
|---|---|---|---|
| Sin apalancar (x1, 5 a la vez) | 650, 594, 680 | 24, 38, 3 | ninguna |
| De prácticas (x1, 8 a la vez) | 619, 592, 676 | 22, 36, 1 | ninguna |
| Apalancado (x2, 8 a la vez) | 614, 564, 873 | 35, 44, 2 | 2, 0, 0 |
| Apalancado con x5 | 162, 184, 1.383 | más de la mitad hasta 2025; 38, 39 y 3 se quedan casi sin nada | |
| Objetivo grande (x3, 8 a la vez) | 495, 462, 1.057 | 50, 53, 4 | 5, 3, 0 |

**Oro y bolsa**, en 6.240 cuentas: la de en medio acaba en 483 | 544 | 513 (2026, hasta marzo) y pierden 66, 9 y 15 de cada 100. No gana en 2021-2023, así que **no pasa entera**. Se instala porque se ha pedido cambiar «rápido», que perdía con cualquier apalancamiento, y es lo menos malo que se ha encontrado fuera de las criptomonedas.

**Descartado:** la tendencia combinada en criptomonedas, que con 500 y compras desde 5 dólares usa un 8 % del dinero y acaba en unos 500; «las 3 más fuertes» (x2: 538 | 464 | 504, y ahora estaría parada); las divisas; las operaciones de minutos; comprar y mantener.

**La aplicación frente a las pruebas.** Se han comparado 2.664 momentos al azar con lo que vería la aplicación: las condiciones coinciden en 99,96 % y la decisión de la IA en 99,0 %. Antes de corregirlo solo coincidía en 81 %, porque la previsión de cuánto se mueve cada moneda aprendía de 120 días y no de todo desde 2020. Ahora la aplicación descarga esas velas la primera vez.

## Lo que hay que saber antes de fiarse

- La ganancia depende de unas pocas operaciones muy buenas. Puede pasar meses sin ganar.
- Se han probado muchas variantes con estos mismos años. Con precios nuevos lo normal es que salga algo peor.
- Las pruebas miran una vez por hora y la aplicación cada segundo.
- La medición con precios nuevos de [BOT-IA-A-PRUEBA](BOT-IA-A-PRUEBA.md) sigue aparte, con su modelo y sus reglas. Lleva muy pocas predicciones para saber si acierta.
- No hay ninguna vía hacia dinero real.

Al actualizar, cada bot cierra lo que abrió con las reglas de antes y empieza otro intento con 500. Las operaciones anteriores se conservan y se ven en «Intentos anteriores».
