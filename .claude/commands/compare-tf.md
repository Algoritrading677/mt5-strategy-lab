---
description: Corre la misma estrategia en varios timeframes y los compara lado a lado.
---

Tomá la estrategia descripta abajo y corré el ciclo completo (codear → compilar →
backtest) en **cada uno de los timeframes indicados**, luego presentá los resultados
lado a lado.

> $ARGUMENTS

Instrucciones:
1. Codeá la estrategia UNA vez (mismo `.mq5`); solo cambia el `timeframe` por corrida.
2. Para cada TF: `run_backtest(name, symbol, timeframe=TF, model=1)`.
   Si la idea ya demostró ser rentable en algún TF, repetí ese con `model=4`.
3. Armá una tabla comparativa con una fila por TF y columnas: Net Profit, PF,
   Max DD %, Trades, Win Rate, Sharpe, Quality Score.
4. Decí en qué timeframe la estrategia se comporta mejor y por qué, con criterio
   (no solo el net profit: mirá drawdown, cantidad de trades y estabilidad).
5. Generá un PDF por el mejor TF con `make_report`.

Si no se especifican timeframes, usá `H1`, `H4` y `D1`.
