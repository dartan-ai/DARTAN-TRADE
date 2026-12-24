# Estado del mercado cripto

La skill `crypto-regime-analyzer` puntúa de 0 a 100 las condiciones del mercado: 0 es defensivo y 100 favorable. Está en `.claude/skills`, copiada sin cambios de [tradermonty/claude-trading-skills](https://github.com/tradermonty/claude-trading-skills) (licencia MIT, commit `6d540e8`).

La usa Claude cuando se le pregunta por el mercado. No forma parte de la aplicación: los bots no la consultan. No pide claves y no envía órdenes; solo lee datos públicos de CoinGecko y Binance.

## Uso

Basta con pedírselo a Claude: «¿cómo está el mercado cripto?» o «¿es momento de las monedas pequeñas?».

A mano, desde la raíz del proyecto (tarda unos 3 o 4 minutos la primera vez del día):

```bash
pip install -r .claude/skills/crypto-regime-analyzer/requirements.txt
python .claude/skills/crypto-regime-analyzer/scripts/crypto_regime_analyzer.py --cache-dir .cache/regimen --output-dir .cache/regimen/informe
```

Los ejemplos de su `SKILL.md` usan la ruta `skills/...`; aquí es `.claude/skills/...`.

## Límites

- La puntuación no está probada como predicción, y su autor lo dice en `references/VALIDATION.md`. Antes de que influya en un bot hay que medirla con datos del pasado.
- La dominancia de Bitcoin necesita 31 días seguidos de datos, guardados siempre en la misma `--cache-dir`. Hasta entonces no cuenta en la nota.
- El apalancamiento viene de `fapi.binance.com`. Si no responde, tampoco cuenta.
- La lista de monedas estables que excluye no incluye RLUSD, que hoy entra como una moneda más.
- Tres de sus pruebas necesitan archivos del repositorio original y fallan en esta copia.
