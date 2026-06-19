---
description: Codea, compila, testea y reporta una estrategia desde una descripción en lenguaje natural.
---

Ejecutá el **pipeline estándar de 1 estrategia** definido en `CLAUDE.md` para la
siguiente idea, de punta a punta y sin pedir confirmación entre pasos:

> $ARGUMENTS

Pasos:
1. `mt5_health()` si es la primera corrida de la sesión.
2. Extraé símbolo, timeframe, entrada, salida, filtros y riesgo. Si falta algo
   crítico sin default razonable, preguntá UNA vez; si no, asumí defaults y documentá.
3. Escribí el `.mq5` COMPLETO (usá el skill `mql5-ea-generator` si está disponible).
4. `write_strategy` → `compile_strategy`. Si hay errores, autocorregí y recompilá
   (máx ~5 intentos).
5. `run_backtest` con `model=1` (rápido). Fechas `2018.01.01`→hoy salvo que se indique otra cosa.
6. Si fue rentable (`net_profit > 0` y `PF >= 1.2`), corré `run_backtest` con `model=4`
   (ticks reales) automáticamente.
7. `make_report` con la descripción y las métricas del mejor test.
8. Mostrá la tabla de métricas en el chat + veredicto + link al PDF.
