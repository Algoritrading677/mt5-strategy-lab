---
description: Procesa muchas ideas de estrategia (lista o PDF) y entrega un reporte por cada una.
---

**Modo fábrica.** Recibís una lista de ideas de estrategia (o la ruta a un PDF/MD
con varias ideas) y tenés que procesarlas TODAS de forma autónoma, una por una.

> $ARGUMENTS

Instrucciones:
1. Si `$ARGUMENTS` es una ruta a un archivo (PDF/MD/TXT), leelo y extraé cada idea
   como una estrategia separada (instrumento + lógica + salida).
2. Para CADA idea, corré el pipeline estándar completo:
   codear → compilar (con autocorrección) → `run_backtest model=1` →
   si sobrevive (`net_profit > 0` y `PF >= 1.2`), `run_backtest model=4`.
3. Guardá las métricas de cada estrategia. No te detengas si una falla: registrala
   como fallida con el motivo y seguí con la siguiente.
4. Al terminar TODAS, generá:
   - Un PDF por estrategia con `make_report`.
   - Una **tabla maestra** en el chat: una fila por estrategia ordenada por
     Quality Score, con Net Profit, PF, Max DD %, Trades, Win Rate y un veredicto
     de una frase (Descartar / Inconcluso / Marginal / Prometedor).
5. Cerrá recomendando cuáles 1-3 valen la pena desarrollar y cuáles descartar.

Trabajá hasta terminar todas las ideas antes de devolver el control. El usuario
espera volver a un reporte terminado, no a una corrida a medias.
