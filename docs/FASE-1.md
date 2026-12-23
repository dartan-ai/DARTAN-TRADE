# Cierre de la fase 1

23 de diciembre de 2026. La arquitectura, las carpetas, las tecnologías, el modelo de datos, las pantallas y el plan están en [ARQUITECTURA.md](ARQUITECTURA.md). La instalación está en el [README](../README.md).

## Funcionalidad

- **Datos:** Kraken como proveedor principal, Binance como respaldo y CoinGecko para los totales del mercado. Cada pantalla indica el origen y si los datos son reales o simulados.
- **Gráfico:** ocho temporalidades, EMA, RSI, MACD, volumen y otros indicadores.
- **Análisis:** tendencia, niveles y señales con sus motivos a favor y en contra. No se emite señal si falta confluencia.
- **Alertas:** en la aplicación, en directo y, si se configura, por Telegram.
- **Paper Trading:** compras y cierres simulados con libro de órdenes, comisión, deslizamiento, stop, objetivo y trailing. Historial exportable a CSV.
- **Riesgo:** bloqueo de las operaciones que superan los límites y parada de emergencia.

## Pruebas ejecutadas

| Prueba | Resultado |
|---|---|
| Backend sobre PostgreSQL 16 y Redis | 75 de 75 |
| Interfaz: pruebas, tipos y compilación | 6 de 6, sin errores |
| Recorrido en Chrome con datos simulados, incluidas 11 pantallas en tamaño móvil | Correcto |
| Recorrido en Chrome con datos reales: panel y compra simulada de BTC/USD | Correcto |
| Indicadores comparados con TA-Lib | Coinciden; MACD y ADX, tras las velas de arranque |
| Cierres de 1 h de Kraken frente a Binance, 720 velas | Diferencia media 0,10 %, máxima 0,22 % |
| Migraciones en PostgreSQL, ida y vuelta | Correcto |
| `docker compose up` con todos los servicios | Correcto en Linux, antes de los últimos cambios de la API y la interfaz |

Para repetirlas, consulta el README.

## Errores encontrados y corregidos

- **El gráfico tardaba más de 40 segundos.** Kraken admite cerca de una consulta pública por segundo y los cálculos de fondo ocupaban la cola. Ahora el gráfico tiene prioridad y aparece en unos 4 segundos. La lista completa tarda cerca de un minuto en el primer arranque.
- **La variación diaria engañaba.** Kraken la da desde las 00:00 UTC. Ahora la de 24 h se calcula con velas; si aún no hay suficientes, se muestra la del día con la etiqueta «hoy».

## Sin comprobar

- El WebSocket contra el Kraken real: la red de desarrollo no lo permite. El código se ha probado contra un servidor local que imita su protocolo. Si falla, la aplicación consulta los precios periódicamente.
- El envío a un Telegram real: solo se ha probado con respuestas simuladas.
- La instalación en Windows.
- La utilidad de las señales: requiere el backtesting de la fase 2.

## Pendiente

Strategies y Backtesting (fase 2), AI Intelligence y News & Sentiment (fase 3) y Live Trading (fase 4). Sus pantallas lo indican. No existe código que envíe órdenes reales.

## Archivos creados

- `Raíz`: .env.example, .gitignore, README.md, docker-compose.yml
- `.github/workflows`: ci.yml
- `backend`: .dockerignore, Dockerfile, alembic.ini, pyproject.toml, requirements.lock
- `backend/app`: __init__.py, container.py, main.py
- `backend/app/alerts`: __init__.py, service.py
- `backend/app/analysis`: __init__.py, indicators.py, levels.py, trend.py
- `backend/app/api`: __init__.py, alerts.py, auth.py, deps.py, market.py, paper.py, risk.py, system.py
- `backend/app/core`: __init__.py, clock.py, config.py, errors.py, events.py, logging.py, security.py, store.py
- `backend/app/db`: __init__.py, audit.py, models.py, session.py, types.py
- `backend/app/market`: __init__.py, global_stats.py, service.py, validation.py
- `backend/app/paper`: __init__.py, execution.py, service.py, stats.py
- `backend/app/providers`: __init__.py, base.py, ccxt_provider.py, registry.py, simulated.py
- `backend/app/risk`: __init__.py, engine.py
- `backend/app/services`: __init__.py, analysis.py, live.py
- `backend/app/signals`: __init__.py, engine.py
- `backend/migrations`: env.py, script.py.mako
- `backend/migrations/versions`: 0001_esquema_inicial.py
- `backend/tests`: conftest.py, test_analysis.py, test_api.py, test_indicators.py, test_market.py, test_risk.py, test_stream.py
- `docs`: ARQUITECTURA.md, FASE-1.md, SEGURIDAD.md
- `frontend`: .dockerignore, Dockerfile, next.config.ts, package-lock.json, package.json, postcss.config.mjs, tsconfig.json
- `frontend/src/app`: globals.css, icon.svg, layout.tsx, providers.tsx
- `frontend/src/app/(app)`: layout.tsx, page.tsx
- `frontend/src/app/(app)/ai-intelligence`: page.tsx
- `frontend/src/app/(app)/alerts`: page.tsx
- `frontend/src/app/(app)/backtesting`: page.tsx
- `frontend/src/app/(app)/charts`: page.tsx
- `frontend/src/app/(app)/history`: page.tsx
- `frontend/src/app/(app)/live-trading`: page.tsx
- `frontend/src/app/(app)/markets`: page.tsx
- `frontend/src/app/(app)/news`: page.tsx
- `frontend/src/app/(app)/paper-trading`: page.tsx
- `frontend/src/app/(app)/portfolio`: page.tsx
- `frontend/src/app/(app)/risk`: page.tsx
- `frontend/src/app/(app)/settings`: page.tsx
- `frontend/src/app/(app)/signals`: page.tsx
- `frontend/src/app/(app)/strategies`: page.tsx
- `frontend/src/app/(app)/technical-analysis`: page.tsx
- `frontend/src/app/login`: page.tsx
- `frontend/src/components`: account.tsx, chart-panel.tsx, chart.tsx, market.tsx, pending.tsx, reading.tsx, shell.tsx, ui.tsx
- `frontend/src/lib`: api.ts, format.test.ts, format.ts, live.tsx, prefs.ts, selection.ts, types.ts
