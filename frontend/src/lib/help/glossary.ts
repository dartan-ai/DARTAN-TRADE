/** Diccionario de la aplicación, para quien no sabe de trading. Frases cortas y un ejemplo con números cuando ayuda. */
export interface Term {
  name: string;
  /** Otros nombres con los que aparece o con los que se busca. */
  aka?: string;
  text: string;
  example?: string;
}

const define = <K extends string>(t: Record<K, Term>) => t;

export const TERMS = define({
  cripto: { name: "Criptomoneda", aka: "activo, moneda, BTC, ETH", text: "Dinero digital cuyo precio cambia a todas horas, también de noche y en fin de semana. Bitcoin (BTC) y Ethereum (ETH) son las más conocidas." },
  accion: { name: "Acción tokenizada", aka: "acciones, bolsa, xStocks, fondo, índice, Apple, SpaceX, Nvidia, S&P 500", text: "Un token de Kraken que sigue el precio de una acción o de un fondo. No es la acción en sí, y puede separarse un poco de su precio oficial, sobre todo con la bolsa cerrada." },
  divisa: { name: "Divisa", aka: "forex, euro, libra, dólar", text: "La moneda de un país. EUR/USD dice cuántos dólares cuesta un euro. Se mueve mucho menos que una criptomoneda." },
  par: { name: "BTC/USD", aka: "par, mercado", text: "Cuántos dólares cuesta un bitcoin. La primera parte es lo que compras y la segunda, con qué lo pagas." },
  variacion: { name: "Variación", aka: "var., 24 h", text: "Cuánto ha subido o bajado el precio en un tiempo. Verde con + es que ha subido; rojo con −, que ha bajado." },
  volumen: { name: "Volumen", aka: "negociado", text: "Cuánto dinero se ha comprado y vendido. Un movimiento con mucho volumen lo respalda más gente." },
  capitalizacion: { name: "Valor de todas las criptos", aka: "capitalización", text: "Lo que valdrían juntas todas las criptomonedas al precio de ahora. El peso de Bitcoin es la parte que le toca a Bitcoin." },
  exchange: { name: "Exchange", aka: "Kraken, Binance", text: "La web donde se compran y venden criptomonedas. Esta aplicación solo lee sus precios: no tiene acceso a ninguna cuenta tuya." },
  volatilidad: { name: "Volatilidad", text: "Cuánto se mueve el precio, hacia arriba o hacia abajo. Más volatilidad es más riesgo, no más ganancia." },

  ficticio: { name: "Dinero ficticio", aka: "paper trading, cuenta simulada, cuenta de práctica", text: "Dinero inventado para practicar con precios de verdad. Aquí no puedes perder ni ganar dinero real." },
  posicion: { name: "Posición abierta", aka: "operación abierta", text: "Algo que has comprado y todavía no has vendido. Lo que ganas o pierdes sigue cambiando hasta que la cierras." },
  cerrar: { name: "Cerrar", aka: "vender, salida", text: "Vender lo que compraste. En ese momento la ganancia o la pérdida queda fija." },
  stop: { name: "Límite de pérdida", aka: "stop, stop-loss", text: "El precio al que se vende solo para no perder más. Se pone siempre antes de comprar. En una caída brusca puede venderse algo más abajo.", example: "Compras a 100 y pones el límite en 95: si baja a 95, se vende y pierdes cerca de un 5 %, más comisiones." },
  objetivo: { name: "Objetivo", aka: "take-profit", text: "El precio al que se vende solo para recoger la ganancia. Es opcional y puede que nunca se alcance.", example: "Compras a 100 con objetivo 110: si llega a 110, se vende." },
  trailing: { name: "Límite que sube", aka: "trailing stop", text: "Un límite de pérdida que sube cuando sube el precio y nunca baja. Sirve para conservar parte de lo ganado." },
  comision: { name: "Comisión", aka: "fee, costes", text: "Lo que cobra el exchange cada vez que compras y cada vez que vendes. Se paga aunque pierdas.", example: "Con un 0,80 % al comprar y otro 0,80 % al vender, el precio tiene que subir alrededor de un 1,6 % solo para no perder." },
  spread: { name: "Spread", aka: "compra / venta", text: "La diferencia entre el precio al que puedes comprar y el precio al que puedes vender en ese mismo momento. Es otro coste." },
  deslizamiento: { name: "Deslizamiento", aka: "slippage, pb, puntos básicos", text: "La diferencia entre el precio que ves y el que consigues de verdad. Se mide en puntos básicos (pb): 100 pb son un 1 %." },
  r: { name: "R", aka: "1 R, múltiplo de R", text: "El resultado comparado con lo que arriesgabas. Sirve para comparar operaciones de distinto tamaño.", example: "Si arriesgabas 50 y ganaste 100, son +2 R. Si saltó el límite, cerca de −1 R." },

  riesgo: { name: "Riesgo por operación", text: "Lo máximo que aceptas perder si una compra sale mal. La aplicación calcula con eso cuánto comprar.", example: "Con 10.000 y un 0,5 %, la aplicación prepara cada compra para perder como mucho unos 50 si salta el límite." },
  exposicion: { name: "Exposición", aka: "invertido", text: "Qué parte de tu dinero está metida en compras. El resto está sin invertir y no corre riesgo." },
  correlacion: { name: "Correlación", text: "Si dos criptomonedas suben y bajan a la vez. Comprar tres que se mueven igual se parece a hacer una sola compra el triple de grande." },
  drawdown: { name: "Drawdown", aka: "caída desde el máximo", text: "Cuánto has bajado desde tu mejor momento.", example: "Si llegaste a 11.000 y ahora tienes 9.900, el drawdown es del 10 %." },
  breaker: { name: "Bloqueo automático", aka: "circuit breaker, rearmar", text: "Si pierdes más de lo que permiten tus límites, la aplicación no te deja comprar más. Está para frenar una mala racha." },

  vela: { name: "Vela", aka: "candle", text: "Cada barra del gráfico resume un rato: dónde empezó el precio, dónde acabó, y el máximo y el mínimo. Verde si subió, roja si bajó." },
  temporalidad: { name: "15m, 1h, 4h, 1d", aka: "temporalidad, marco temporal, timeframe", text: "Cuánto dura cada vela: 15 minutos, 1 hora, 4 horas o 1 día. Las cortas cambian mucho y engañan más." },
  tendencia: { name: "Tendencia", aka: "alcista, bajista, lateral", text: "El rumbo general del precio. Alcista: sube. Bajista: baja. Lateral: va y viene sin rumbo claro. Puede cambiar en cualquier momento." },
  soporte: { name: "Soporte y resistencia", aka: "niveles, toques", text: "Precios en los que antes se frenó la caída (soporte) o la subida (resistencia). Son zonas aproximadas y a menudo se rompen." },
  ema: { name: "Media (EMA, SMA)", aka: "EMA 9, EMA 21, EMA 50, EMA 200", text: "El precio medio de las últimas velas, dibujado como una línea suave. El número dice cuántas velas cuenta. Con el precio por encima, suele venir subiendo." },
  rsi: { name: "RSI", aka: "sobrecompra, sobreventa", text: "Un número de 0 a 100 que mide lo rápido que se ha movido el precio. Por encima de 70 ha subido muy deprisa y por debajo de 30 ha caído muy deprisa. No significa que vaya a girar." },
  macd: { name: "MACD", aka: "histograma, momentum, impulso", text: "Compara dos medias para ver si el movimiento gana o pierde fuerza." },
  bollinger: { name: "Bandas de Bollinger", text: "Dos líneas alrededor del precio que se separan cuando se mueve mucho y se juntan cuando está tranquilo." },
  vwap: { name: "VWAP", text: "El precio medio al que se ha negociado, contando más los momentos con más dinero en juego." },
  atr: { name: "ATR", text: "Cuánto se suele mover el precio en una vela. La aplicación lo usa para no poner el límite de pérdida demasiado cerca." },
  adx: { name: "ADX", text: "Mide si hay una tendencia fuerte, sea de subida o de bajada. Por debajo de 20 suele no haber un rumbo claro." },
  obv: { name: "OBV", text: "Suma el volumen de las velas que suben y resta el de las que bajan, para ver si entra o sale dinero." },
  fibonacci: { name: "Fibonacci", text: "Líneas en porcentajes fijos del último movimiento, donde algunos esperan que el precio se pare. Es orientativo." },

  senal: { name: "Señal", text: "Un aviso de que varias pistas apuntan al mismo lado. No sabe lo que va a pasar y no es una orden de compra." },
  confluencia: { name: "Puntos de 100", aka: "confluencia, a favor, en contra", text: "Cuánto coinciden las pistas entre sí. 60 de 100 no es un 60 % de probabilidad de ganar: es la coincidencia mínima para avisar." },
  apalancamiento: { name: "Apalancamiento", aka: "x2, x3, x5, x10, leverage, margen", text: "Mover más dinero del que pones. Con x5, si pones 50 mueves 250: ganas cinco veces más si sube y pierdes cinco veces más si baja." },
  liquidacion: { name: "Liquidación", aka: "liquidar, liquidado, perder todo", text: "Cuando las pérdidas de una operación apalancada se comen casi todo lo que pusiste, el exchange la cierra a la fuerza y te quedas sin ese dinero." },
  financiacion: { name: "Financiación", aka: "funding, coste del apalancamiento", text: "Lo que se paga por mantener abierta una operación apalancada. Se cobra varias veces al día sobre todo el dinero que mueves." },
  estrategia: { name: "Estrategia", aka: "bot, automático", text: "Unas reglas fijas que dicen cuándo comprar y cuándo vender. Si la activas, la aplicación las sigue sola con dinero ficticio." },
  backtest: { name: "Probar con el pasado", aka: "backtesting, histórico", text: "Ver qué habría pasado si hubieras seguido una estrategia en años anteriores. Que funcionara antes no asegura que funcione después." },
  walkforward: { name: "Walk-forward y fuera de muestra", aka: "método", text: "Formas de no hacerse trampas: la estrategia se ajusta con unos años y se examina con otros que no había visto." },
  mantener: { name: "Comprar y mantener", aka: "referencia, buy and hold", text: "Comprar al principio y no tocar nada. Si una estrategia no mejora esto, no compensa el esfuerzo." },
  acierto: { name: "Tasa de acierto", text: "Qué parte de las operaciones acabó en ganancia. Sola no dice nada.", example: "Acertar 8 de 10 ganando 10 cada vez y perder 50 en las otras dos deja −20." },
  profit: { name: "Profit factor", text: "Lo ganado dividido entre lo perdido. Por encima de 1 se gana en total; por debajo, se pierde." },
  esperanza: { name: "Esperanza por operación", text: "Lo que se ganó o se perdió de media en cada operación. Si es negativa, operar más hace perder más." },
  sharpe: { name: "Sharpe y Sortino", text: "Comparan lo ganado con los sustos que hubo por el camino. Más alto es mejor; cerca de 0 o negativo, no compensó." },
  azar: { name: "Compatible con el azar", aka: "sin ventaja demostrada, no concluyente, intervalo", text: "El resultado podría ser simple suerte. Con pocas operaciones no se puede saber si una estrategia funciona." },

  modelo: { name: "Modelo de IA", aka: "inteligencia artificial, regresión, Random Forest, XGBoost", text: "Un programa que busca patrones en precios pasados. Se examina con datos que no había visto y, si no mejora una regla sencilla, la aplicación no publica su predicción." },
  auc: { name: "AUC y log loss", text: "Notas del examen de la IA. Un AUC de 0,50 es como tirar una moneda. En log loss, menos es mejor." },
  regimen: { name: "Régimen de mercado", text: "El ambiente actual: si el precio sube, baja o va de lado, y si está tranquilo o agitado." },
  anomalia: { name: "Anomalía", text: "Una vela fuera de lo normal por precio o por volumen. Avisa de que ha pasado algo, no de lo que viene después." },
  sentimiento: { name: "Sentimiento", text: "Si el titular de una noticia suena bien o mal. Lo decide un programa, a veces se equivoca y no predice el precio." },
});
export type TermId = keyof typeof TERMS;

export const GROUPS: { title: string; terms: TermId[] }[] = [
  { title: "Lo básico", terms: ["cripto", "accion", "divisa", "par", "variacion", "volumen", "capitalizacion", "exchange", "volatilidad"] },
  { title: "Comprar y vender", terms: ["ficticio", "posicion", "cerrar", "stop", "objetivo", "trailing", "comision", "spread", "deslizamiento", "r"] },
  { title: "Cuidar el dinero", terms: ["riesgo", "exposicion", "correlacion", "drawdown", "breaker", "apalancamiento", "liquidacion", "financiacion"] },
  { title: "Leer el gráfico", terms: ["vela", "temporalidad", "tendencia", "soporte", "ema", "rsi", "macd", "bollinger", "vwap", "atr", "adx", "obv", "fibonacci"] },
  { title: "Señales, estrategias y pruebas", terms: ["senal", "confluencia", "estrategia", "backtest", "walkforward", "mantener", "acierto", "profit", "esperanza", "sharpe", "azar"] },
  { title: "IA y noticias", terms: ["modelo", "auc", "regimen", "anomalia", "sentimiento"] },
];

const plain = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** Términos que contienen todas las palabras buscadas, sin distinguir acentos. Primero, los que coinciden en el nombre. */
export function searchTerms(raw: string): TermId[] {
  const words = plain(raw).split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const has = (text: string) => words.every((w) => plain(text).includes(w));
  const all = GROUPS.flatMap((g) => g.terms);
  const named = all.filter((k) => has(`${TERMS[k].name} ${TERMS[k].aka ?? ""}`));
  return [...named, ...all.filter((k) => !named.includes(k) && has(`${TERMS[k].name} ${TERMS[k].aka ?? ""} ${TERMS[k].text}`))];
}
