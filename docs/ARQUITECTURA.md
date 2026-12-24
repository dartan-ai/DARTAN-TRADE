# Arquitectura

## Visión general

```mermaid
flowchart LR
  subgraph Fuentes
    K[Kraken REST y WebSocket]
    B[Binance datos públicos]
    G[CoinGecko]
    N[RSS: medios, bancos centrales, SEC]
    SO[Bluesky, Hacker News, índice de miedo]
  end
  subgraph API[API FastAPI, un proceso]
    P[providers] --> M[market: conmutación, validación, caché]
    M --> A[analysis: indicadores, niveles, tendencia]
    A --> S[signals: confluencia]
    M --> L[live: precios, vigilancia, escaneo]
    S --> L
    L --> AL[alerts]
    R[risk] --> PT[paper]
    M --> PT
    NW[news: lectura, historias, sentimiento] --> AL
    M --> ML[ml: modelos y validación]
    NW --> SC[social: comentarios, tono, conclusiones]
    M --> SC
  end
  K --> P
  B --> P
  G --> M
  N --> NW
  SO --> SC
  AL --> T[Telegram]
  API <--> DB[(PostgreSQL)]
  API <--> RD[(Redis)]
  W[Next.js] <-->|/api y /api/ws| API
  U[Navegador] <--> W
```

Es un monolito modular. Cada módulo tiene una responsabilidad y los de cálculo (`analysis`, `signals`, `risk`, `paper/execution`) son funciones puras, sin red ni base de datos. El backtesting los reutiliza: el tamaño de cada posición sale del mismo `risk` que usa Paper Trading.

## Carpetas

```text
backend/
  app/
    api/         Rutas HTTP y WebSocket, validación de entradas, autenticación
    alerts/      Reglas, sucesos y envío a Telegram
    backtest/    Motor vela a vela, métricas, walk-forward, informe
    analysis/    Indicadores, soportes y resistencias, clasificación de tendencia
    core/        Configuración, registros, errores, eventos, caché, contraseñas
    db/          Modelos, tipos exactos de dinero y fecha, auditoría
    ml/          Regímenes, volatilidad, dirección, anomalías, patrones e informe
    exchange/    Órdenes reales en Kraken, sin conectar a la aplicación
    market/      Conmutación entre proveedores, control de calidad, datos globales
    news/        Lectura de RSS, clasificación, historias y sentimiento
    social/      Comentarios de redes públicas, filtro de publicidad, tono, temas que crecen y conclusiones cada 4 horas
    plans/       Planes de inversión: comprar un reparto con dinero ficticio, seguirlo y venderlo
    paper/       Cuenta simulada, modelo de ejecución, estadísticas
    providers/   Contrato de proveedor, adaptador CCXT, acciones de Kraken, mercado simulado
    risk/        Límites, tamaño de posición y comprobación de órdenes
    services/    Análisis combinado y tareas en segundo plano
    strategies/  Catálogo de estrategias y su ejecución en simulación
    signals/     Motor de señales por confluencia
    container.py Construcción de los servicios
    main.py      Aplicación FastAPI
  migrations/    Migraciones de Alembic
  tests/
  tools/         Entrenamiento del modelo de sentimiento
frontend/src/
  app/           Pantallas (una carpeta por sección del menú)
  components/    Gráfico, listas, lectura de señales, cuenta, estructura
  lib/           Cliente de la API, precios en directo, formato, preferencias
docs/
docker-compose.yml
```

## Tecnologías

| Capa | Elección | Motivo |
|---|---|---|
| Interfaz | Next.js 16, React 19, TypeScript, Tailwind 4 | Lo previsto en el proyecto |
| Gráficos | TradingView Lightweight Charts 5 | Velas y paneles de indicadores con licencia Apache 2.0 |
| API | Python 3.12+, FastAPI, Pydantic | Mismo lenguaje que el análisis |
| Análisis | pandas, NumPy | Indicadores propios, contrastados con TA-Lib en las pruebas |
| Modelos | SciPy, scikit-learn, XGBoost | Se entrenan en el propio equipo, en segundo plano |
| Mercado | CCXT | Una sola interfaz para Kraken, Binance y los que se añadan |
| Datos | PostgreSQL 16, SQLAlchemy 2, Alembic | SQLite solo para desarrollo |
| Caché y límites | Redis 7 | Memoria si no está configurado |


## Modelo de datos

| Tabla | Contenido |
|---|---|
| `users`, `sessions` | Propietario y sesiones. Solo se guarda el hash de contraseñas y testigos |
| `candles` | Velas cerradas. Clave: proveedor, mercado, temporalidad y hora |
| `watchlist` | Activos vigilados |
| `signals` | Señales con sus evidencias, riesgos y niveles. Única por vela y dirección |
| `risk_settings` | Límites, parada de emergencia y circuit breaker |
| `paper_accounts`, `paper_positions`, `equity_points` | Cuenta simulada, operaciones y curva de capital |
| `strategy_configs` | Parámetros, activos y estado de cada estrategia |
| `backtests` | Petición, resumen y resultado de cada prueba |
| `analyses` | Petición, estado y resultado de cada análisis de AI Intelligence |
| `news` | Titulares con fuente, fecha de publicación, enlace, tema y sentimiento. Se borran a los 90 días |
| `social_posts` | Comentarios públicos, con el autor sustituido por un código. Se borran a los 14 días |
| `daily_digests`, `social_reviews` | Hechos de cada día y de cada 4 horas, de los que salen las conclusiones |
| `trainings` | Resultado de cada repaso semanal de la IA del bot |
| `alert_rules`, `alert_events` | Reglas y avisos |
| `telegram_links` | Bot y chat conectados desde Ajustes, con el token cifrado |
| `audit_log` | Registro de solo inserción de órdenes, rechazos y cambios |

El dinero usa `NUMERIC(28,10)`, nunca coma flotante. Las fechas son UTC en el servidor y hora local en pantalla.

## Decisiones que conviene conocer

**Kraken como proveedor principal.** Varios medios informaron en diciembre de 2026 de que Binance cierra las cuentas de España, Francia, Italia y Polonia. Kraken tiene licencia MiCA. Binance se usa solo a través de `data-api.binance.vision`, que no requiere cuenta.

**USD y USDT no son lo mismo.** `BTC/USD` se consulta en Kraken como BTC/USD y en Binance como BTC/USDT. La interfaz muestra siempre el mercado real, las series de dos proveedores nunca se mezclan y cada posición se valora y se cierra en el proveedor donde se abrió.

**Precio en vivo.** Kraken puede tardar medio minuto en cruzar una operación en BNB o LINK, así que el precio que se muestra es el punto medio entre la mejor compra y la mejor venta (`Quote.mark`), que cambia con cada oferta. Con el libro vacío o un spread superior al 1 % se usa la última operación. El servidor envía los cambios agrupados cada segundo. Las velas, las alertas de precio y los análisis siguen usando solo operaciones reales. Si se corta el WebSocket, los precios se consultan cada pocos segundos. La tabla con todos los mercados se actualiza cada 5 segundos. La cabecera enseña si va en directo, cuándo llegó el último precio y el ritmo elegido en ese dispositivo, 1 o 5 segundos: solo cambia lo que se pinta (`lib/feed.ts`), no lo que recibe el servidor ni lo que vigila las operaciones. La conexión se rehace al volver a la aplicación, al recuperar la red o tras 15 segundos de silencio; el servidor envía algo cada 5 como máximo.

**Logotipos.** Los más conocidos van en `frontend/public/logos`. El resto los descarga el servidor de CoinGecko cuando hacen falta y los guarda en `DARTAN_CACHE_DIR`. `backend/app/market/logos.json` trae ya las direcciones comprobadas, y se completan una vez por semana. Como hay monedas distintas con las mismas siglas, solo se acepta un logotipo si también coincide el precio. Sin coincidencia se muestran las siglas.

**Acciones, índices y divisas.** `providers/kraken_tokens.py` lee los tokens de acciones y fondos de Kraken, que CCXT todavía no admite. Conservan la `x` minúscula de Kraken (`AAPLx/USD`), así que no se confunden con una criptomoneda de siglas iguales. `market/groups.py` decide el grupo de cada activo y guarda los nombres comprobados. Sus precios se consultan cada 4 segundos, y solo de lo que se sigue. El resumen de mercado, los movimientos fuertes y los bots siguen usando solo criptomonedas, porque lo medido es de ellas. La cuenta de práctica rechaza lo que no se paga en su moneda.

**Bolsa abierta o cerrada.** Kraken pone en `post_only` los mercados cerrados. `MarketService.is_open(símbolo)` lo dice y se revisa cada 5 minutos: con la bolsa cerrada hay precio, pero ni la cuenta de práctica ni los planes compran o venden, y un límite de pérdida espera a que abra. Los sectores y las palabras de búsqueda están en `market/groups.py`.

**Planes de inversión.** `plans/service.py` compra contra el libro de órdenes real con la comisión de Kraken Pro (0,08 % en acciones y fondos, 0,20 % en lo demás) y guarda cada compra en `invest_plans`. O se compra todo o no se compra nada. El valor se calcula al consultarlo y la evolución sale de las velas, así que no hay ninguna tarea de fondo. El histórico con saltos imposibles de un día a otro no se enseña.

**Variación de 24 horas.** El ticker REST de Kraken compara con la apertura del día UTC; su WebSocket, con el precio de hace 24 horas. La interfaz indica cuál muestra.

**Calidad antes que señal.** Cada serie se limpia y se mide: filas imposibles, huecos y retraso. Si está atrasada o incompleta se puede ver, pero no genera señales. Los huecos no se rellenan.

**Sin mirar al futuro.** Señales y niveles usan solo velas cerradas. Un soporte o resistencia necesita cinco velas posteriores para existir, y la ruptura se compara con niveles calculados sin la vela que rompe. Hay pruebas que lo comprueban.

**Señales por confluencia.** Hacen falta un disparador en la última vela, al menos tres de cinco familias de evidencia, 60 puntos y que ninguna temporalidad superior apunte en contra. Pesos y umbrales son una elección inicial razonada, no el resultado de una optimización.

**Backtesting sin trampas.** Una regla se evalúa al cierre de una vela y se ejecuta en la apertura siguiente. Si una vela toca stop y objetivo, cuenta el stop. Los parámetros se eligen solo con datos anteriores al tramo de prueba. El margen de error crece con el número de pruebas distintas hechas sobre el mismo mercado.

**Histórico de Binance, operativa en Kraken.** Son mercados distintos (USDT y USD). La diferencia es pequeña en precio, pero el volumen no es el mismo y los filtros de volumen pueden actuar en velas distintas.

**Un modelo solo habla si mejora la referencia.** Cada modelo aprende de velas anteriores a las que se usan para medirlo, y entre ambas se descartan las que aún no tenían resultado. Se publica una predicción solo si supera a una regla sencilla con un margen del 99 %, ajustado por el número de modelos comparados. Si no, la pantalla lo dice.

**Modo «solo análisis».** Es un límite más del motor de riesgo: bloquea cualquier compra, manual o automática, y no toca las salidas de lo ya comprado.

**Decisiones de tipos.** Las fechas de la Reserva Federal, el BCE, la inflación y el empleo de Estados Unidos se copian a mano de sus calendarios en `news/calendar.py`. Hay que ampliarlas cada año.

**La IA no opera.** Ni los modelos ni el sentimiento cambian las señales, las estrategias o el tamaño de una posición.

**Noticias con su fecha.** Se usa la fecha de publicación, nunca la de modificación. Pasadas 24 horas, el titular se marca como antiguo, y solo se avisa de los publicados hace menos de dos horas. La misma historia en varios medios cuenta una vez.

**Sentimiento con un modelo propio.** Es una regresión logística guardada como texto en `news/sentiment_model.json`. No envía los titulares a ningún servicio y puede explicar qué palabras han pesado. Los comunicados oficiales no se valoran.

**Los comentarios son datos, nunca órdenes.** Las conclusiones salen de reglas fijas sobre recuentos; ningún texto de un comentario puede cambiar lo que hace la aplicación. No cuentan la publicidad, los mensajes repetidos ni más de tres al día de la misma cuenta. El bot no los usa, porque en las pruebas no mejoró con ellos.

**El repaso semanal no cambia nada solo.** Compara, con datos no vistos, cómo aprende hoy la IA del bot con aprender de tres años, de toda la historia o de todas las monedas a la vez. Un candidato que gane tiene que superar después la prueba del bot, con comisiones.

**El riesgo incluye los costes.** El tamaño de la posición descuenta comisiones de entrada y salida y deslizamiento. Si falta la correlación entre dos activos, se supone que existe.

**Un precio antiguo no decide nada.** Sin precio reciente no se ejecutan stops ni se admiten órdenes; se avisa de la desconexión.

## Pantallas

- **Dashboard:** resumen de mercado, lista, gráfico, lectura del activo, cartera, actividad y movimientos. Los paneles se pueden ocultar.
- **Charts:** velas, volumen, EMA, SMA, Bollinger, VWAP, Fibonacci, niveles, RSI, MACD, ADX, ATR y OBV.
- **Lectura del activo:** una balanza muestra qué evidencias apoyan la señal y cuáles la contradicen.
- **Paper Trading:** calcula cantidad, costes y límites antes de confirmar.
- **Strategies:** parámetros, activos, últimas pruebas y activación en Paper Trading.
- **Backtesting:** comparación, curva de capital, distribución, tramos de walk-forward, operaciones y exportación.
- **AI Intelligence:** rango previsto, dirección, régimen, anomalías, patrones, calidad de las señales e informe descargable.
- **News & Sentiment:** titulares con filtros, resumen de sentimiento, estado de cada fuente y método.
- **Qué dice la gente:** conclusiones cada 4 horas y de cada día, agenda de acontecimientos, temas que empiezan a crecer, comentarios con su tono, estado de las fuentes y si han servido para acertar.
- **Live Trading:** cambia entre «Solo análisis» y «Práctica», y comprueba con datos de la cuenta los requisitos previos. No existe el modo real.

## Plan por fases

1. **MVP (hecha).** Datos reales, gráfico, indicadores, tendencias, señales, alertas, riesgo y paper trading.
2. **Estrategias y backtesting (hecha).** Las seis estrategias, histórico largo, métricas completas, pruebas fuera de muestra y walk-forward. Resultado: ninguna ha demostrado ventaja después de costes.
3. **Inteligencia (esta versión).** Regímenes, anomalías y modelos con validación temporal; noticias y sentimiento. Resultado: se puede estimar cuánto se moverá el precio, no hacia dónde.
4. **Ejecución real en Kraken.** Claves cifradas sin permiso de retirada, conciliación, segundo factor y periodo previo obligatorio en simulación. Antes hace falta una revisión legal y de seguridad. El envío de órdenes está escrito y probado contra un Kraken de mentira, sin conectar: [DINERO-REAL.md](DINERO-REAL.md).
5. **Producto.** Varios usuarios, tareas separadas de la API, observabilidad. Las acciones, los índices, los metales y las divisas ya están, como datos y en simulación.
