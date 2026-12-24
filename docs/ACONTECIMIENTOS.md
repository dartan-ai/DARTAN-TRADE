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
