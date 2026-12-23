# Diseño de la interfaz

Pensada para alguien que no sabe de trading: primero qué pasa y cuánto dinero ficticio hay, después el detalle técnico. Se definió con la skill `ui-ux-pro-max`, incluida en `.claude/skills`. De su propuesta se descartaron el morado y la letra Orbitron, porque restan seriedad y legibilidad.

- **Colores:** se definen en `frontend/src/app/globals.css` y se usan por su nombre (`brand`, `up`, `down`, `caution`). El dorado es solo para la acción principal y la sección activa. Verde y rojo son solo para subidas y bajadas, siempre con signo, flecha o texto.
- **Navegación:** menú lateral agrupado en PC. En el móvil, barra inferior con las cuatro secciones más usadas y **Más**.
- **Tamaños táctiles:** 44 px como mínimo en botones, campos y selectores con `pointer-coarse`. Los campos usan 16 px en el móvil para que la página no se amplíe al escribir.
- **Textos:** en español sencillo. El término técnico va detrás, como apoyo.
- **Gráfico:** empieza con velas, volumen y EMA 50. El resto está en **Indicadores**.
- **Ayuda:** cada pantalla tiene la suya en el botón **Ayuda** de la cabecera, y la guía completa está en **Empieza aquí**. Los textos están en `frontend/src/lib/help`. Al añadir una pantalla hay que escribir su ayuda en `screens.ts`: una prueba lo comprueba.
