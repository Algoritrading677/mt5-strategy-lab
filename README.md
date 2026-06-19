# MT5 Strategy Lab

**Backtesting autónomo de estrategias en MetaTrader 5 con Claude Code.**
Describís una estrategia en lenguaje natural y Claude la programa en MQL5, la
compila, corrige sus propios errores, corre el backtest en el Strategy Tester y te
entrega un reporte en PDF con la curva de equity. Vos solo ponés las ideas.

> 100% local y 100% Python — sin SDK de .NET ni conectores compilados. Solo Windows.

---

## ✨ Qué hace

- Escribe el Expert Advisor en **MQL5** a partir de tu descripción.
- Lo **compila headless** con MetaEditor y se **autocorrige** leyendo el log (hasta ~5 intentos).
- Corre el **Strategy Tester** por línea de comandos: símbolo, timeframe, fechas, balance, modelo de ticks.
- **Screening rápido** (OHLC M1) y, si sobrevive, **test realista** (ticks generados o reales).
- Genera un **PDF** con tabla de métricas, **curva de equity + drawdown** y una interpretación.
- Modo **visual**: MT5 se abre directo en la pestaña Graph y ves la curva dibujarse en vivo.

## 🧱 Cómo está armado

| Capa | Archivo(s) | Rol |
|------|-----------|-----|
| Bridge | `bridge/compiler.py`, `bridge/mt5_tester.py`, `bridge/results_parser.py`, `bridge/reporter.py` | Compila, testea y reporta. |
| Servidor MCP | `bridge/server.py` | Expone el bridge a Claude Code como herramientas. |
| Workflow | `CLAUDE.md`, `.claude/commands/` | Hace autónomo a Claude (`/backtest`, `/compare-tf`, `/factory`). |

---

## 📋 Requisitos

- **Windows 10/11** (en Mac, una VM/VPS con Windows — MT5 lo requiere).
- **MetaTrader 5** de cualquier broker (demo sirve), abierto al menos una vez.
- **Python 3.10+** (marcá *Add Python to PATH* al instalar).
- **Claude Code** instalado y con sesión iniciada.

---

## 🚀 Instalación

```bash
# 1. Cloná el repo
git clone https://github.com/<tu-usuario>/mt5-strategy-lab.git
cd mt5-strategy-lab

# 2. Instalá las dependencias
pip install -r requirements.txt

# 3. Configurá tus rutas de MT5 (autodetecta tu instalación)
python configure.py
```

`configure.py` busca tus instalaciones de MetaTrader y crea `bridge/local_settings.py`
con tus rutas (ese archivo está **gitignoreado** — tus datos nunca se suben).

<details>
<summary>¿Preferís configurarlo a mano?</summary>

Copiá `bridge/local_settings_example.py` a `bridge/local_settings.py` y completá:

```python
MT5_TERMINAL_PATH = r"C:\Program Files\YourBroker MetaTrader 5\terminal64.exe"
MT5_DATA_FOLDER   = "TU_ID_DE_TERMINAL_DE_32_CHARS"   # o la ruta completa
```

El ID lo sacás en MT5: **Archivo → Abrir carpeta de datos** (la última carpeta de la ruta).
Alternativamente, podés definir las variables de entorno `MT5_TERMINAL_PATH` y `MT5_DATA_FOLDER`.
</details>

**Verificá que quedó bien:**

```bash
python -c "from bridge.config import get_config; import json; print(json.dumps(get_config().validate(), indent=2))"
```

Todos los `*_exists` deben dar `true`.

### Registrar el servidor MCP en Claude Code

```bash
claude mcp add mt5-bridge -- python -m bridge.server
```

<details>
<summary>O a mano en tu config de Claude Code</summary>

```json
{
  "mcpServers": {
    "mt5-bridge": {
      "command": "python",
      "args": ["-m", "bridge.server"],
      "cwd": "C:\\ruta\\a\\mt5-strategy-lab"
    }
  }
}
```
</details>

Reiniciá Claude Code y las herramientas aparecen automáticamente.

---

## 🎯 Uso

Abrí Claude Code dentro de la carpeta del proyecto (toma el `CLAUDE.md`) y escribí en
lenguaje natural:

```
/backtest Breakout de tendencia en oro (XAUUSD) en H1. Long cuando el cierre supera
el máximo de las últimas 20 velas y el precio está sobre la EMA200. SL 1.5 ATR, TP 2R,
desde 2018, con spread y comisión realistas.
```

Claude: escribe el MQL5 → compila (se autocorrige) → screening rápido → si es rentable,
test realista → PDF con la curva → tabla y veredicto.

| Comando | Para qué |
|---------|----------|
| `/backtest` | Una estrategia, ciclo completo hasta el PDF. |
| `/compare-tf` | La misma estrategia en varios timeframes, comparados. |
| `/factory` | Muchas ideas (lista o PDF), un reporte por cada una. |

**Modo visual:** pedile que corra en visual y MT5 se abre en la pestaña Graph dibujando
la curva en vivo (no necesita clics; el bridge edita `terminal.ini` antes de lanzar).

---

## 🗂️ Estructura

```
mt5-strategy-lab/
├── bridge/
│   ├── config.py                  # código (sin datos personales)
│   ├── local_settings_example.py  # template → copiá a local_settings.py
│   ├── compiler.py                # compila .mq5 headless
│   ├── mt5_tester.py              # corre el Strategy Tester
│   ├── results_parser.py          # parsea reportes HTML
│   ├── reporter.py                # PDF con curva de equity + drawdown
│   ├── mt5_window.py              # abre MT5 en la pestaña Graph (modo visual)
│   └── server.py                  # servidor MCP
├── tools/                         # diagnósticos opcionales (requieren pywin32)
├── .claude/commands/              # /backtest, /compare-tf, /factory
├── CLAUDE.md                      # el "cerebro" del workflow
├── configure.py                   # setup interactivo (autodetecta MT5)
├── requirements.txt
└── README.md
```

---

## 🔧 Troubleshooting

| Síntoma | Solución |
|---------|----------|
| Las tools no aparecen en Claude Code | Revisá la ruta/`cwd` del MCP y reiniciá Claude Code. |
| `terminal_exists: false` | Re-corré `python configure.py` o editá `bridge/local_settings.py`. |
| `No report file generated` | Usá el nombre exacto del símbolo (Market Watch) y verificá las fechas. |
| `total_trades: 0` | Las condiciones son muy rígidas — afloja filtros. |
| "real ticks absent" / se cuelga en `model=4` | El broker no tiene ticks reales tan atrás. Usá `model=4` en años recientes o `model=0` para historia completa. No es un error. |

---

## 🔒 Privacidad

Tus rutas, estrategias y reportes **nunca** se versionan: `bridge/local_settings.py`,
`*.mq5`/`*.ex5`, `reports/` y `bt_*.htm` están en el `.gitignore`. Antes de hacer push,
corré `git status` y confirmá que no aparezca nada personal.

## ⚠️ Aclaración

Ningún backtester es la realidad. MT5 en ticks reales es lo más cerca que llega el
testing retail, pero el rendimiento pasado nunca garantiza resultados en vivo. Esta es
una herramienta de investigación, no una recomendación de inversión. La calidad del
resultado depende de la precisión de tu descripción.

## 📄 Licencia

MIT — ver [LICENSE](LICENSE).
