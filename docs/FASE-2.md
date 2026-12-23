# Cierre de la fase 2: estrategias y backtesting

23 de diciembre de 2026.

## Resultado principal

**Ninguna estrategia ha demostrado ventaja después de costes, y las señales de la aplicación tampoco.** De 60 combinaciones de estrategia, activo y temporalidad con la comisión del 0,80 %, 26 pierden de forma consistente, 10 no se distinguen del azar y 24 tienen menos de 30 operaciones. Ninguna es favorable.

Rentabilidad en % del capital, walk-forward, solo en los tramos de prueba:

| Estrategia | BTC 1h | ETH 1h | SOL 1h | BTC 4h | ETH 4h | SOL 4h | BTC 1d | ETH 1d | SOL 1d |
|---|---|---|---|---|---|---|---|---|---|
| Trend Following | -28,9 ✗ | -20,5 ✗ | -20,1 ✗ | -7,1 ~ | -2,6 ~ | -1,4 ~ | +1,3 ? | +2,4 ? | -3,1 ? |
| EMA Crossover | -16,5 ✗ | -17,3 ✗ | -11,3 ✗ | -4,8 ~ | -6,0 ~ | -1,5 ~ | -2,7 ? | -1,3 ? | +0,5 ? |
| RSI Reversal | -20,7 ✗ | -14,3 ✗ | -15,0 ✗ | -8,8 ✗ | -9,1 ✗ | -9,1 ✗ | -1,1 ? | -3,4 ? | -1,2 ? |
| Breakout | -21,8 ✗ | -14,9 ✗ | -21,5 ✗ | -6,2 ~ | -0,1 ~ | -6,3 ~ | +3,3 ? | -0,8 ? | +3,7 ? |
| Momentum | -12,0 ✗ | -3,8 ? | -5,7 ? | -8,1 ✗ | +0,4 ? | -7,9 ~ | +3,9 ? | +0,4 ? | +1,5 ? |
| Bollinger Reversion | -12,9 ✗ | -7,7 ✗ | -10,0 ✗ | -2,4 ? | -3,1 ? | -1,1 ? | -0,1 ? | +0,6 ? | -1,9 ? |
| Señales de DARTAN | -34,7 ✗ | -34,0 ✗ | -29,2 ✗ | -21,1 ✗ | -13,8 ✗ | -13,2 ✗ | – | – | – |
| *Comprar y mantener* | -13,3 | -7,9 | -13,7 | +2,1 | -8,4 | -9,5 | +34,0 | +11,2 | +36,9 |

✗ pierde de forma consistente · ~ compatible con el azar · ? menos de 30 operaciones

Lo que se puede concluir:

- **Las señales de DARTAN pierden de forma consistente en los seis casos probados** (1 h y 4 h, tres activos). No deben usarse como motivo único para comprar.
- **La comisión pesa mucho.** 32 de las 60 combinaciones ganan antes de costes, pero solo 10 después. Cuanto más corta la temporalidad, más operaciones y más comisiones.
- **En 1 día los números son mejores, pero no bastan:** ninguna combinación llega a 30 operaciones.

Para medir la sensibilidad a la comisión, las mismas pruebas de 4 h con un 0,25 % por lado. Tampoco hay ninguna favorable:

| Estrategia | BTC 4h | ETH 4h | SOL 4h |
|---|---|---|---|
| Trend Following | -1,2 ~ | +2,6 ~ | +2,8 ~ |
| EMA Crossover | -2,0 ~ | -3,0 ~ | -1,3 ~ |
| RSI Reversal | -8,1 ~ | -8,0 ✗ | -5,6 ~ |
| Breakout | +1,6 ~ | +5,6 ~ | -2,3 ~ |
| Momentum | -7,0 ~ | -0,3 ~ | -3,6 ~ |
| Bollinger Reversion | -2,3 ~ | -1,3 ? | -0,2 ? |
| Señales de DARTAN | -10,9 ~ | -7,6 ~ | -8,0 ~ |
| *Comprar y mantener* | +2,4 | -8,2 | -9,3 |

Condiciones: velas de Binance (BTC/USDT, ETH/USDT y SOL/USDT) hasta el 22 de diciembre de 2026, desde el 23 de diciembre de 2023 en 1 h, de 2020 en 4 h y de 2017 en 1 día (SOL, desde que cotiza). La segunda mitad de cada periodo es la de prueba. Deslizamiento de 5 pb, spread supuesto de 5 pb, riesgo del 0,5 % por operación y exposición máxima del 25 %, también para comprar y mantener.

## Funcionalidad

- **Strategies:** Trend Following, EMA Crossover, RSI Reversal, Breakout, Momentum y Bollinger Reversion, más las señales de la aplicación. Parámetros con límites, entradas y salidas explicadas, stop, objetivo y trailing.
- **Ejecución en Paper Trading:** al activar una estrategia, opera sola en la cuenta simulada al cerrar cada vela. Toda compra pasa por el motor de riesgo. Desactivada, sigue atendiendo la salida de lo que abrió. Nunca toca posiciones manuales.
- **Backtesting:** parámetros fijos, fuera de muestra (70/30) y walk-forward en seis tramos. Compara varias estrategias a la vez.
- **Métricas:** rentabilidad total y anualizada, acierto, profit factor, Sharpe, Sortino, drawdown, esperanza, ganancia y pérdida medias, comisiones, deslizamiento, distribución y curva de capital.
- **Conclusión estadística:** exige 30 operaciones y un intervalo que no toque el cero. El margen se amplía con cada prueba distinta sobre el mismo mercado.
- **Exportación:** informe HTML, que se imprime o se guarda como PDF desde el navegador, y CSV de operaciones.
- **Trade History:** resultados por estrategia y origen de cada operación.

## Cómo ejecutarlo

Actualiza con `git pull` y abre `iniciar.cmd`; con Docker, `docker compose up -d --build`. La base de datos se amplía sola y conserva la cuenta y las operaciones. Después entra en **Backtesting** y pulsa **Comparar 7 estrategias**.

## Pruebas ejecutadas

| Prueba | Resultado |
|---|---|
| Backend sobre SQLite | 110 de 110 |
| Interfaz: pruebas, tipos y compilación | 6 de 6, sin errores |
| Motor frente a casos calculados a mano: entrada en la apertura siguiente, huecos, stop y objetivo en la misma vela, trailing, costes | Correcto |
| Las reglas no cambian al añadir velas futuras; los parámetros elegidos no cambian al alterar el tramo de prueba | Correcto |
| Señales reconstruidas en el histórico frente a las del análisis en directo | Coinciden |
| Mercados aleatorios: el sistema no debe encontrar ventaja | Correcto |
| Ampliar una base de datos de la fase 1 con una operación guardada | La conserva |
| Recorrido en Chrome con datos reales, escritorio y móvil | Correcto |
| Estrategia activada con velas reales de Kraken: revisó dos activos al cerrar la vela de 15 minutos | Correcto, sin señal en esa vela |

## Errores encontrados y corregidos

- **La comparación tardaba 99 segundos en 1 h.** Ahora tarda unos 50, casi todos en reconstruir las señales de DARTAN. Las otras seis estrategias se calculan en segundos.

## Sin comprobar

- Una compra automática con precios reales: ninguna señal saltó durante la prueba. Con datos de prueba, compra y vende bien.
- La actualización en Windows.

## Supuestos

- El histórico es de Binance porque Kraken solo publica 720 velas por temporalidad. El precio es muy parecido, pero el volumen no.
- El spread histórico no está disponible y se supone fijo. El deslizamiento también, así que en momentos de pánico el resultado real sería peor.
- Cada estrategia se prueba sola, sin los bloqueos por pérdida diaria o drawdown de la cuenta.

## Pendiente

AI Intelligence y News & Sentiment (fase 3), y Live Trading (fase 4). Con estos resultados no hay motivo para operar con dinero real.

## Archivos creados

- `backend/app/api/backtests.py`
- `backend/app/api/strategies.py`
- `backend/app/backtest/__init__.py`
- `backend/app/backtest/engine.py`
- `backend/app/backtest/metrics.py`
- `backend/app/backtest/report.py`
- `backend/app/backtest/service.py`
- `backend/app/backtest/validation.py`
- `backend/app/market/history.py`
- `backend/app/strategies/__init__.py`
- `backend/app/strategies/base.py`
- `backend/app/strategies/confluence.py`
- `backend/app/strategies/library.py`
- `backend/app/strategies/runner.py`
- `backend/migrations/versions/0002_estrategias_y_backtesting.py`
- `backend/tests/test_backtest.py`
- `backend/tests/test_strategies.py`
- `docs/FASE-2.md`
- `frontend/src/components/backtest.tsx`
