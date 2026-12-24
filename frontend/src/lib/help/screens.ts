import type { TermId } from "./glossary";

export interface ScreenHelp {
  name: string;
  /** Para qué sirve la pantalla, en una o dos frases. */
  what: string;
  steps: string[];
  /** El error más fácil de cometer aquí. */
  careful?: string;
  terms: TermId[];
}

/** Ayuda de cada pantalla. La clave es su dirección. Toda pantalla del menú debe tener la suya. */
export const SCREENS: Record<string, ScreenHelp> = {
  "/": {
    name: "Inicio",
    what: "Un resumen de todo: cuánto dinero ficticio tienes, cómo va el mercado y qué ha pasado.",
    steps: [
      "Mira tu cuenta de práctica: la cifra grande es lo que tienes en total.",
      "Pulsa una criptomoneda de tu lista para ver su gráfico y lo que dicen las pistas.",
      "Para probar, pulsa «Practicar una compra».",
      "Si ves demasiadas cosas, pulsa «Personalizar» y quita los bloques que no uses.",
    ],
    careful: "Que algo aparezca en «Mayores subidas» no quiere decir que vaya a seguir subiendo.",
    terms: ["ficticio", "variacion", "tendencia", "confluencia", "capitalizacion"],
  },
  "/markets": {
    name: "Precios",
    what: "Los precios de criptomonedas, acciones, índices, metales y divisas, y tu lista de favoritos, que es la que vigila la aplicación.",
    steps: [
      "Elige un grupo, como «Acciones», y dentro un sector; o escribe en el buscador, por ejemplo SpaceX, Nvidia o petróleo.",
      "Pulsa «Añadir» para ponerlo en tu lista. Caben 30.",
      "Pulsa su nombre para abrir el gráfico.",
    ],
    careful: "Las monedas con poco volumen son más difíciles de vender a buen precio. Para aprender, empieza con BTC o ETH.",
    terms: ["accion", "divisa", "par", "variacion", "volumen", "spread", "temporalidad", "tendencia"],
  },
  "/charts": {
    name: "Gráfico",
    what: "La historia del precio en un dibujo. Hacia la derecha pasa el tiempo; hacia arriba, sube el precio.",
    steps: [
      "Elige el activo arriba a la izquierda.",
      "Elige cuánto dura cada vela. Para empezar, 4h o 1d se leen mejor que 1m.",
      "Mira primero el rumbo general: si sube, baja o va de lado.",
      "Añade líneas en «Indicadores», de una en una. Más líneas no aciertan más.",
      "Con los botones de dibujo puedes marcar un precio, trazar una línea o medir cuánto cambió entre dos puntos. Los dibujos se quedan guardados en este navegador.",
    ],
    careful: "La última vela puede seguir abierta y cambiar hasta que se cierre.",
    terms: ["vela", "temporalidad", "tendencia", "ema", "volumen", "soporte", "rsi", "macd", "bollinger", "vwap", "adx", "atr", "obv", "fibonacci"],
  },
  "/social": {
    name: "Qué dice la gente",
    what: "Lee comentarios públicos sobre criptomonedas y cada 4 horas saca conclusiones en lenguaje sencillo. También avisa de los acontecimientos que vienen y de lo que empieza a comentarse.",
    steps: [
      "Lee las conclusiones de las últimas 4 horas. Con el desplegable puedes ver las anteriores y las de días enteros.",
      "Fíjate en si la gente y el precio van en el mismo sentido.",
      "En «Lo que viene» tienes las fechas que pueden mover el mercado, y en «Empieza a comentarse», los temas que crecen.",
      "Más abajo tienes los comentarios, con el enlace al original.",
    ],
    careful: "Que mucha gente hable de una moneda no significa que vaya a subir. A veces es una campaña para vendértela cara.",
    terms: ["sentimiento", "volatilidad"],
  },
  "/moves": {
    name: "Movimientos fuertes",
    what: "Las criptomonedas que han subido o bajado mucho más de lo normal en 24 horas. Se revisan tu lista y las 12 del bot cada hora.",
    steps: [
      "Mira cuántas veces supera lo normal: un 5 % es mucho en Bitcoin y poco en otras.",
      "Lee «Qué se ve»: si hay más dinero en juego y si se mueven todas o solo esa.",
      "Mira «Qué ha solido pasar después» y compáralo con un momento cualquiera.",
      "Los avisos llegan solos. Para apagarlos, entra en «Avisos».",
    ],
    careful: "Cuando te enteras de una subida muy fuerte, casi siempre llegas tarde: en 7 de cada 10 casos, un día después el precio no estaba más alto.",
    terms: ["variacion", "volumen", "volatilidad", "comision", "azar"],
  },
  "/news": {
    name: "Noticias",
    what: "Titulares sobre criptomonedas y de los bancos centrales, con enlace a la noticia original. Casi todos están en inglés.",
    steps: [
      "Marca «Solo las que pueden mover el mercado» para ver lo importante.",
      "Pulsa el titular para leer la noticia completa.",
      "Pulsa «Positiva» o «Negativa» para ver qué palabras han pesado.",
      "Mira «Próximas decisiones de tipos»: esos días el precio suele moverse más.",
    ],
    careful: "Cuando lees una noticia, el precio suele haberse movido ya. No compres solo por un titular.",
    terms: ["sentimiento", "volatilidad"],
  },
  "/alerts": {
    name: "Avisos",
    what: "Dile a la aplicación qué quieres vigilar y te avisa cuando ocurra, para no estar mirando la pantalla.",
    steps: [
      "En «Nueva alerta», elige qué vigilar. Lo más fácil es un precio.",
      "Escribe el valor y pulsa «Crear alerta».",
      "Lo que vaya ocurriendo sale en «Lo que ha pasado».",
      "Para cambiar el valor de una alerta, pulsa el lápiz.",
      "Para recibirlos en el móvil, conecta Telegram en «Ajustes».",
    ],
    careful: "Un aviso cuenta algo que ya ha pasado. No te dice que compres. El PC tiene que estar encendido con la aplicación abierta.",
    terms: ["senal", "confluencia", "temporalidad", "rsi", "volumen"],
  },
  "/paper-trading": {
    name: "Practicar",
    what: "Aquí compras y vendes con dinero ficticio, para aprender sin perder el tuyo.",
    steps: [
      "Elige qué comprar, por ejemplo BTC. También hay acciones, índices, metales y divisas.",
      "Pulsa «Rellenar los dos precios por mí»: pone el límite de pérdida y el objetivo.",
      "Deja vacío «Dinero que quieres gastar» y se calcula solo para no arriesgar de más. Si prefieres decidirlo tú, escribe un importe.",
      "Lee lo que perderías si llega al límite y lo que ganarías si llega al objetivo. Si te avisa de que el objetivo está demasiado cerca, súbelo. Si te parece bien, pulsa «Comprar en simulación».",
      "La compra aparece en «Posiciones abiertas». Se vende sola al llegar a uno de los dos precios, o cuando pulses «Cerrar».",
    ],
    careful: "Si no te deja comprar, mira las líneas con una ✕: dicen qué límite no se cumple. No es un fallo, te está protegiendo.",
    terms: ["stop", "objetivo", "trailing", "posicion", "cerrar", "comision", "deslizamiento", "atr"],
  },
  "/plans": {
    name: "Planes de inversión",
    what: "Repartes una cantidad ficticia entre varias empresas, fondos o monedas y ves cómo va con el tiempo.",
    steps: [
      "Elige un ejemplo o añade lo que quieras con el buscador.",
      "Escribe cuánto dinero y qué parte va a cada cosa. Tiene que sumar 100 %.",
      "Pulsa «Ver cómo quedaría» para ver el coste y cómo habría ido en el pasado.",
      "Pulsa «Invertir en simulación». Podrás venderlo todo cuando quieras, si la bolsa está abierta.",
    ],
    careful: "Un plan no tiene límite de pérdida: si las empresas bajan, el plan baja con ellas. Que haya subido el último año no dice que vaya a seguir subiendo.",
    terms: ["ficticio", "accion", "comision", "spread", "drawdown"],
  },
  "/portfolio": {
    name: "Mi cartera",
    what: "En qué está repartido tu dinero ficticio y cómo ha cambiado desde que empezaste.",
    steps: [
      "Mira la curva: si sube, tu cuenta gana; si baja, pierde.",
      "En «Distribución» ves cuánto hay en cada criptomoneda y cuánto está sin invertir.",
      "En «Posiciones» puedes vender o cambiar los precios de salida.",
    ],
    careful: "Tener dinero sin invertir no es un error. Muchas veces lo mejor es esperar.",
    terms: ["posicion", "exposicion", "drawdown", "stop", "objetivo"],
  },
  "/history": {
    name: "Historial",
    what: "Todas las operaciones que ya cerraste y si, en conjunto, ganas o pierdes.",
    steps: [
      "Mira primero «Resultado neto»: lo que has ganado o perdido con las comisiones ya restadas.",
      "Mira cuánto se ha ido en comisiones. Si es mucho, estás operando demasiado.",
      "Arriba puedes ver solo las que hiciste tú, las del bot o las de una estrategia.",
      "En «Por motivo de salida» ves si se vende más por el límite de pérdida o por el objetivo.",
    ],
    careful: "Con menos de 30 operaciones, ganar o perder puede ser solo suerte.",
    terms: ["acierto", "profit", "esperanza", "comision", "drawdown", "r"],
  },
  "/risk": {
    name: "Límites de riesgo",
    what: "Tus frenos de seguridad. Ninguna compra se hace si se los salta.",
    steps: [
      "Si estás empezando, no cambies nada: los valores que trae son prudentes.",
      "Mira las barras de «Uso actual». Naranja es que estás cerca del límite.",
      "Si algo va mal, «Parada de emergencia» vende todo y bloquea las compras hasta que la quites.",
    ],
    careful: "Subir los límites para recuperar lo perdido es la forma más rápida de perder más.",
    terms: ["riesgo", "exposicion", "correlacion", "drawdown", "breaker"],
  },
  "/signals": {
    name: "Señales",
    what: "La lista de momentos en los que varias pistas apuntaron al mismo lado.",
    steps: [
      "Pulsa una señal de la lista para ver por qué saltó.",
      "Lee las pistas a favor y también las que van en contra.",
      "Si apunta a subida, puedes probarla con «Practicar con dinero simulado» y ver cómo acaba.",
    ],
    careful: "Al probarlas con datos del pasado, las señales de subida perdieron dinero en los seis casos medidos. Úsalas para aprender, no para comprar con dinero real.",
    terms: ["senal", "confluencia", "tendencia", "stop", "objetivo", "temporalidad"],
  },
  "/technical-analysis": {
    name: "Análisis técnico",
    what: "Todo lo que la aplicación mide de una criptomoneda, en una sola pantalla. Es la más técnica: no hace falta para empezar.",
    steps: [
      "Lee el primer cuadro: dice si el precio sube, baja o va de lado.",
      "Mira cuánto coinciden las pistas y, si no hay señal, por qué.",
      "El resto son los números de detrás. Puedes ignorarlos hasta que los necesites.",
    ],
    careful: "Son datos de lo que ya ha pasado. Ninguno asegura lo siguiente.",
    terms: ["tendencia", "confluencia", "soporte", "ema", "rsi", "macd", "bollinger", "vwap", "atr", "adx", "obv", "fibonacci"],
  },
  "/ai-intelligence": {
    name: "Análisis con IA",
    what: "Programas que estudian miles de velas de una criptomoneda y dicen también cuánto se equivocan.",
    steps: [
      "Elige criptomoneda y duración de las velas, y pulsa «Analizar». Puede tardar unos minutos.",
      "Mira «Cuánto puede moverse»: es el rango en el que espera el precio.",
      "Mira «Hacia dónde». Si pone «Sin predicción», la IA no ha encontrado ninguna ventaja y lo dice claro.",
    ],
    careful: "La IA estima mejor cuánto se moverá el precio que si subirá o bajará. No la uses como adivina.",
    terms: ["modelo", "volatilidad", "regimen", "anomalia", "auc"],
  },
  "/bot": {
    name: "Bot automático",
    what: "Cuatro programas que operan solos, siempre con dinero ficticio, tanto si los precios suben como si bajan. «Objetivo grande» apuesta muy fuerte para intentar pasar de 500 a 4.000, con criptomonedas y también con acciones como Nvidia o SpaceX, fondos de Wall Street y oro. Los cuatro deciden cada segundo, sin esperar a ninguna hora. «Sin apalancar» y «Apalancado» se fijan en la tendencia de los últimos meses y siguen las mismas reglas, pero el segundo mueve más dinero del que pone. El de prácticas se fija en la de los últimos días y opera más, para coger experiencia.",
    steps: [
      "Arriba eliges qué bot quieres ver y comparas cuánto dinero tiene cada uno.",
      "En «Objetivo grande», la barra dice cuánto le falta. Si se queda casi sin nada, empieza otro intento con 500 nuevos y conserva lo que ha aprendido.",
      "Debajo, «Qué ha aprendido» apunta algo de cada operación cerrada. Cada 4 horas repasa su forma de entrar y dice si la cambia.",
      "Enciéndelo con el interruptor. En «Ajustes» decides su dinero y su tope de pérdida diaria, que ahora está quitado, menos en «Objetivo grande», que siempre empieza con 500 y no tiene tope.",
      "En «Qué ve ahora mismo» tienes cada criptomoneda, revisada cada segundo, y cuántas condiciones le faltan. El de prácticas puede ver lo contrario que los otros dos, porque mira solo las últimas horas.",
      "En el apalancado, elige el nivel en «Cuánto apalancamiento». Debajo tienes lo que habría pasado con cada uno.",
      "En el de prácticas, «Qué ha aprendido» dice cuánto apuesta según le ha ido, y «Su cuaderno» resume cómo le sale cada tipo de operación.",
      "Para pararlo del todo, pulsa «Vender todo y apagar». Solo aparece si tiene algo abierto.",
    ],
    careful: "No está demostrado que ninguno gane dinero, y tanto «Objetivo grande» como el apalancado pueden perderlo todo. «Objetivo grande» lo perdió casi todo la mayoría de las veces en las pruebas. El de prácticas perdió en las pruebas. El tope diario frena las operaciones nuevas, pero no cierra las que ya tienen. El PC tiene que estar encendido para que trabajen.",
    terms: ["estrategia", "apalancamiento", "liquidacion", "financiacion", "stop", "comision", "azar"],
  },
  "/strategies": {
    name: "Estrategias",
    what: "Reglas que compran y venden solas, siempre con dinero ficticio.",
    steps: [
      "Lee el resumen de una estrategia y pulsa «Probar con el pasado» antes de nada.",
      "Si quieres verla trabajar, elige en qué criptomonedas y actívala con el interruptor.",
      "Vuelve en unos días y mira en «Historial», por estrategia, si gana o pierde.",
    ],
    careful: "Ninguna estrategia gana siempre. Mira qué dieron sus pruebas y no la actives solo por el nombre.",
    terms: ["estrategia", "backtest", "azar", "stop", "trailing", "atr", "ema"],
  },
  "/backtesting": {
    name: "Probar con el pasado",
    what: "Comprueba qué habría pasado si hubieras usado una estrategia en años anteriores, con sus comisiones.",
    steps: [
      "Elige criptomoneda y estrategias. Lo demás puedes dejarlo como está.",
      "Pulsa el botón y espera. Puedes irte a otra pantalla mientras tanto.",
      "Lee la conclusión, que está escrita en una frase.",
      "Compárala con «Comprar y mantener»: si no lo mejora, no compensa.",
    ],
    careful: "Si repites pruebas hasta que una salga bien, seguramente has encontrado suerte, no una buena estrategia.",
    terms: ["backtest", "walkforward", "mantener", "azar", "r", "comision", "acierto", "profit", "drawdown", "sharpe"],
  },
  "/settings": {
    name: "Ajustes",
    what: "Recibir avisos en el móvil, proteger tu cuenta, ver las copias de seguridad y reiniciar la cuenta de práctica.",
    steps: [
      "Para que los avisos te lleguen al móvil, conecta Telegram. Son dos pasos y se hace una vez.",
      "Las copias de seguridad se hacen solas. De vez en cuando, descarga una y guárdala en otro sitio.",
      "Para usarla en el móvil, sigue el primer cuadro.",
      "Si los precios no se mueven, mira «Conexiones».",
      "Para empezar de cero, elige el capital y pulsa «Reiniciar cuenta con estos valores».",
    ],
    careful: "Pon un capital parecido al que tendrías de verdad. Practicar con un millón no enseña lo mismo que con mil.",
    terms: ["exchange", "comision", "deslizamiento", "ficticio"],
  },
  "/live-trading": {
    name: "Trading real",
    what: "Aquí eliges si la aplicación compra con dinero ficticio o solo analiza, y ves qué te falta antes de plantearte usar dinero de verdad. Operar con dinero real no está disponible.",
    steps: [
      "Deja puesto el modo «Práctica» si quieres comprar y vender o tener el bot en marcha.",
      "Usa «Solo análisis» si quieres que no se compre nada durante un tiempo.",
      "Repasa la lista de requisitos de vez en cuando. Cumplirla no asegura que vayas a ganar.",
    ],
    careful: "No des nunca tus claves de un exchange a nadie que te prometa ganancias.",
    terms: ["exchange", "ficticio", "comision"],
  },
};

/** Ayuda de una dirección, o nada si es una pantalla sin ayuda propia. */
export const helpFor = (path: string): ScreenHelp | undefined => SCREENS[path === "/" ? "/" : `/${path.split("/")[1]}`];
