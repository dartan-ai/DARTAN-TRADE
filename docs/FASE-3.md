# Cierre de la fase 3: AI Intelligence y News & Sentiment

23 de diciembre de 2026.

## Resultado principal

**Los modelos estiman mejor que una regla sencilla cuánto puede moverse el precio, pero no hacia dónde.** Por eso la aplicación muestra un rango previsto y, en los siete casos medidos, ninguna predicción de subida o bajada.

| Mercado | Volatilidad: reducción del error | Dirección |
|---|---|---|
| BTC 15m | 15,3 % | Ningún modelo supera la referencia |
| BTC 1h | 9,0 % | Ningún modelo supera la referencia |
| BTC 4h | 9,7 % | Ningún modelo supera la referencia |
| BTC 1d | 10,5 % | Ningún modelo supera la referencia |
| ETH 4h | 11,7 % | Ningún modelo supera la referencia |
| ETH 1d | 8,0 % | Ningún modelo supera la referencia |
| SOL 4h | 12,3 % | Ningún modelo supera la referencia |

- **Rango previsto:** está pensado para contener el precio el 80 % de las veces. En la prueba lo hizo entre el 80 % y el 84,6 %.
- **Dirección:** se probaron regresión logística, Random Forest y XGBoost. Su AUC quedó entre 0,50 y 0,53, donde 0,50 equivale a tirar una moneda.
- **Calidad de las señales:** en los cinco casos con operaciones suficientes, el clasificador no distingue con claridad las que acabarán en ganancia. En 1 día hay menos de 300 operaciones y no se evalúa.
- **Patrones de velas:** ninguno cambió de forma medible lo que hizo el precio después.
- **Sentimiento:** acierta el 68,5 % de 4.291 titulares de 2026 que no había visto. Responder siempre la clase más común acierta el 39,1 %. Confunde positivo con negativo en el 7,2 %.

Los datos son velas de Binance (BTC/USDT, ETH/USDT y SOL/USDT) hasta el 23 de diciembre de 2026.

## Funcionalidad

**AI Intelligence.** Elige activo y temporalidad y pulsa **Analizar**. El cálculo corre en segundo plano, entre unos segundos en 1 día y uno o dos minutos en 15 minutos.

- **Cuánto puede moverse:** rango previsto con un 80 % de cobertura y cuántas veces lo cumplió en la prueba.
- **Hacia dónde:** comparación de los tres modelos con la frecuencia histórica. Solo hay predicción si alguno la supera con claridad.
- **Régimen de mercado:** tramos de tendencia y volatilidad, con su duración habitual.
- **Anomalías:** velas fuera de lo normal y su causa.
- **Patrones de velas, calidad de las señales y estadística del periodo.**
- **Informe** descargable en HTML con método y límites.

**News & Sentiment.** Lee CoinDesk, Cointelegraph, Decrypt, la Reserva Federal, el Banco Central Europeo y la SEC.

- Cada titular muestra fuente, fecha y enlace original. A partir de 24 horas se marca como **Antigua**.
- Filtros por periodo, tema, sentimiento y noticias que pueden mover el mercado.
- Al pulsar la valoración se ven las palabras que más han pesado.
- Resumen de sentimiento de 24 horas, con un mínimo de cinco historias. La misma historia en varios medios cuenta una vez.
- Alerta nueva: **Noticia que puede mover el mercado**, también por Telegram.

Ni los modelos ni el sentimiento cambian las señales, las estrategias o las órdenes simuladas.

## Cómo ejecutarlo

En Windows sin Docker: abre `parar.cmd`, ejecuta `git pull` y abre `iniciar.cmd`. El primer arranque tarda más, porque instala dependencias y compila la interfaz. Con Docker: `git pull` y `docker compose up -d --build`. La base de datos se amplía sola y conserva la cuenta y las operaciones.

## Pruebas ejecutadas

| Prueba | Resultado |
|---|---|
| Backend sobre SQLite | 159 de 159 |
| Interfaz: pruebas, tipos y compilación | 6 de 6, sin errores |
| Los cálculos no cambian al añadir velas futuras | Correcto |
| Mercado aleatorio: no debe haber predicción | Correcto |
| Mercado predecible a propósito: debe detectarse | Correcto |
| Lectura de los seis canales reales | 141 noticias, ninguna descartada |
| Ampliar una base de datos de la fase 2 con cuenta, lista y alerta | Las conserva |
| Recorrido en Chromium con datos reales, escritorio y móvil | Correcto |
| Recorrido en modo simulado | Correcto. No consulta noticias y avisa de que los datos son sintéticos |

Para repetirlas: `pytest` y `ruff check .` en `backend`; `npm test`, `npm run typecheck` y `npm run build` en `frontend`.

## Errores encontrados y corregidos

- El régimen cambiaba casi en cada vela y dos regímenes podían llamarse igual.
- Dos noticias sobre empresas distintas podían unirse como una sola historia.
- Las sanciones rutinarias de la SEC se marcaban como decisiones importantes, y se escapaban robos y decisiones de tipos.
- La Reserva Federal respondió una vez con un error 404 y después funcionó. La pantalla muestra el fallo y lo reintenta sola.

## Sin comprobar

- Un aviso de noticia enviado a un Telegram real. Con datos de prueba, el aviso se crea una sola vez por historia.
- La actualización en un PC con Windows. Las pruebas del servidor sí se ejecutan en Windows en cada pull request.

## Límites y supuestos

- **Solo titulares en inglés.** El modelo de sentimiento aprendió de 54.534 titulares cripto etiquetados por otro modelo de IA ([datos](https://huggingface.co/datasets/HiyawErtiro/bitcoin-news-sentiments-latest), licencia MIT). Con textos financieros etiquetados por personas acierta alrededor del 64 %.
- **Falla con negaciones y giros.** «SEC drops lawsuit against Coinbase» sale como negativa.
- **El tema y la importancia se deciden por palabras clave**, así que habrá errores.
- **No hay calendario económico.** Los datos macro llegan solo como noticia.
- **Los medios tienen condiciones de uso.** Hay que revisarlas antes de comercializar la aplicación.
- Quien analiza muchos mercados acabará viendo alguna mejora por azar. El margen del 99 % lo reduce, pero no lo elimina.

## Pendiente

Live Trading (fase 4). Con estos resultados sigue sin haber motivo para operar con dinero real.

## Archivos creados

- `backend/app/api/intelligence.py`
- `backend/app/api/news.py`
- `backend/app/ml/__init__.py`
- `backend/app/ml/anomalies.py`
- `backend/app/ml/direction.py`
- `backend/app/ml/evaluation.py`
- `backend/app/ml/features.py`
- `backend/app/ml/patterns.py`
- `backend/app/ml/regimes.py`
- `backend/app/ml/report.py`
- `backend/app/ml/service.py`
- `backend/app/ml/signals.py`
- `backend/app/ml/statistics.py`
- `backend/app/ml/volatility.py`
- `backend/app/news/__init__.py`
- `backend/app/news/classify.py`
- `backend/app/news/feed.py`
- `backend/app/news/sentiment.py`
- `backend/app/news/sentiment_model.json`
- `backend/app/news/service.py`
- `backend/app/news/sources.py`
- `backend/migrations/versions/0003_inteligencia_y_noticias.py`
- `backend/tests/test_intelligence.py`
- `backend/tests/test_news.py`
- `backend/tools/train_sentiment.py`
- `docs/FASE-3.md`
- `frontend/src/components/insight.tsx`
