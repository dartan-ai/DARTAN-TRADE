# Adelantarse a los acontecimientos

La pregunta es si algo que se sabe **antes** de que se mueva el precio ayuda a prever cuánto se moverá, hacia dónde, o a que el bot gane más. Este protocolo se escribió el 24/12/2026, antes de calcular ningún resultado.

## Qué se mira

- **Agenda con fecha conocida:** decisiones de la Reserva Federal y del BCE, inflación (IPC) y empleo de Estados Unidos, y vencimiento mensual de opciones (último viernes). Las fechas salen de las páginas oficiales; el vencimiento se calcula. Solo cuentan las reuniones previstas, no las de urgencia, que nadie conocía.
- **Sucesos en titulares:** los siete tipos que ya reconoce la aplicación (robos, solvencia, decisiones regulatorias, altas y bajas en exchanges, tipos de interés, datos macroeconómicos y movimientos bruscos).
- **Temas que crecen de golpe:** días en que una moneda sale en los titulares al menos 3 veces y al menos 3 veces más que su media de los 30 días anteriores. Para Bitcoin y Ethereum, lo mismo con los comentarios de Hacker News.

No se usan los desbloqueos de monedas: no se ha encontrado una fuente gratuita con condiciones claras.

## Datos y reglas

- Precios diarios de Binance de las 12 monedas del bot. 59.250 titulares con fecha, hasta el 13/07/2026, sin hora. Comentarios de Hacker News con hora.
- Un titular del día D solo se usa desde el cierre de D. La agenda se conoce de antemano.
- Se elige con **2018–2023** y se confirma con **2024 en adelante**. Solo cuenta lo que supera las dos partes con el mismo signo: la primera, con un margen del 95 % corregido por el número de pruebas de su grupo; la segunda, del 95 % corregido por las que lleguen a ella.
- La significación se calcula desplazando en el tiempo el calendario de sucesos 2.000 veces, para respetar que los precios tienen rachas.

## Pruebas

1. **Agenda y Bitcoin** (5 calendarios): tamaño del movimiento del día frente a lo previsto con los días anteriores, comparado con el mismo día de la semana; y dirección el día antes, el mismo día y el siguiente. 20 pruebas.
2. **Titulares** (7 tipos): tamaño y dirección en 1 y 7 días después del cierre, de la moneda nombrada o, si no hay ninguna, de Bitcoin. 28 pruebas. Aparte, sin contar como prueba, cuánto se había movido ya ese día.
3. **Temas que crecen** (titulares y Hacker News): tamaño y dirección, esta según el tono, en 1 y 7 días. 8 pruebas.
4. **Una IA con todo junto:** previsión del tamaño y de la dirección de Bitcoin al día siguiente con agenda, titulares y temas, frente a la misma sin ellos. Reentrena cada 30 días solo con el pasado. 2 pruebas.
5. **El bot de siempre, comprando**, con el simulador y la regla de aceptación de REDES-E-HISTORIA.md: G1, no abre el día anterior a la Reserva Federal o al IPC; G2, no compra una moneda con un robo o problema de solvencia en los 7 últimos días; G3, no compra una moneda que esté creciendo de golpe en titulares. 3 pruebas.

No se añadirá ninguna prueba después de ver los resultados. Lo que no pase se enseña como información y se apunta en cada operación simulada, sin decidir nada.

## Resultados

Medido el 24/12/2026. **De las 61 pruebas, ninguna supera las dos partes. No hay nada que avise de forma fiable antes que el precio, así que los bots no deciden con esto.**

- **Agenda.** Ninguna de las 20 pasa. La más clara es la dirección de Bitcoin el día de la Reserva Federal en 2018–2023 (p = 0,037, y hacía falta 0,0025), que desaparece desde 2024.
- **Titulares.** Ninguna de las 28 pasa. Las altas y bajas en exchanges parecen ir seguidas de movimientos mayores, pero solo hay 22 casos en la primera parte y 8 en la segunda.
- **Temas que crecen.** Ninguna de las 8 pasa. Los días en que una moneda sale mucho más en los titulares, su precio se mueve bastante más de lo normal (p = 0,0005 y 0,001), pero **ese mismo día**. Después hay un indicio de que retrocede (p = 0,04 y 0,02), insuficiente con la corrección. Es lo contrario de adelantarse: comprar lo que ya está en boca de todos.
- **La IA con todo junto.** El error del tamaño no cambia (+0,002 y −0,001, con márgenes que incluyen el cero). Al acertar la dirección, el área bajo la curva es 0,541 y 0,507, sin mejora significativa (0,5 es azar).
- **El bot:**

| | Las 12 del bot | Mejora | Las nunca usadas | Mejora |
|---|---|---|---|---|
| Bot actual | 1.856 | | 407 | |
| G1 | 1.768 | 4,9 % | 404 | 17,8 % |
| G2 | 2.158 | 21,7 % | | |
| G3 | 1.857 | 58,8 % | | |

G2 termina con más dinero, pero con altibajos mayores: por eso solo mejora en el 21,7 % de las mezclas, y hacía falta el 80 %. G1 se aplicó a las compras de los dos días anteriores. G2 y G3 no se midieron con las monedas nunca usadas porque los titulares casi no las nombran.

### Límites

- Los titulares tienen día, pero no hora. Un aviso que se adelante unos minutos u horas no se puede ver aquí.
- Las fechas del IPC y del empleo se copiaron de las páginas de la Oficina de Estadísticas Laborales; las de la Reserva Federal y el BCE, de las suyas.
- No se midieron actualizaciones de red ni desbloqueos.

Por eso la aplicación lo sigue midiendo hacia delante, ya con hora: revisa cada 4 horas y cada bot apunta en sus operaciones el tono, cuánto más se habla de la moneda y qué venía en los 7 días siguientes.

### Fuentes de la agenda

[Reserva Federal](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm), [BCE](https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html), [Oficina de Estadísticas Laborales](https://www.bls.gov/schedule/2027/home.htm) y [ethereum.org](https://ethereum.org/roadmap/glamsterdam/), que da el 26/01/2027 como fecha sin confirmar. Hay que copiar las fechas de nuevo cada año.
