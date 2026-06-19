"""
MT5 Window Helper.

Python port of tools/focus_graph_tab.ps1, generalized to any broker/user.

Instead of clicking the GUI, it edits the terminal's `config/terminal.ini`
BEFORE launch so MT5 opens on the Graph tab (TesterTab=4) — that's how you get
to "watch the equity curve draw itself" during a visual run.

IMPORTANT: MT5 must be CLOSED when you patch the ini. MT5 rewrites terminal.ini
on a clean shutdown, so patch it right before launching (a forced kill does not
overwrite it).

terminal.ini is UTF-16 encoded.
"""

import re
from pathlib import Path
from typing import Optional, Tuple, Dict, Any

from .config import get_config, Config

# Tester tabs:  Overview=0  Settings=1  Inputs=2  Backtest=3  Graph=4
GRAPH_TAB = 4


def patch_terminal_ini(
    config: Optional[Config] = None,
    tester_tab: int = GRAPH_TAB,
    window: Optional[Tuple[int, int, int, int]] = None,  # (left, top, right, bottom)
    hide_navigator: bool = True,
) -> Dict[str, Any]:
    """
    Patch config/terminal.ini so the next MT5 launch shows the Graph tab.

    Args:
        tester_tab: which tester tab to open on (4 = Graph / equity curve).
        window: optional (left, top, right, bottom) in pixels to place the
                window (e.g. right half of a 3200px-wide screen: (1600,0,3200,1900)).
                Leave None to keep MT5's current position (safest cross-machine).
        hide_navigator: hide the Navigator panes for a clean view.
    """
    cfg = config or get_config()
    ini_path = cfg.mt5_data_folder / "config" / "terminal.ini"

    if not ini_path.exists():
        return {
            "ok": False,
            "error": (f"terminal.ini not found at {ini_path}. "
                      "Open MT5 and run at least one backtest first so it gets created."),
        }

    content = ini_path.read_text(encoding="utf-16", errors="ignore")

    # Force the Graph tab + windowed (not fullscreen)
    content = re.sub(r'(?m)^TesterTab=\d+', f'TesterTab={tester_tab}', content)
    content = re.sub(r'(?m)^Fullscreen=\d+', 'Fullscreen=0', content)

    # Optional explicit window placement
    if window is not None:
        left, top, right, bottom = window
        content = re.sub(r'(?m)^Left=\d+',   f'Left={left}',   content)
        content = re.sub(r'(?m)^Top=\d+',    f'Top={top}',     content)
        content = re.sub(r'(?m)^Right=\d+',  f'Right={right}',  content)
        content = re.sub(r'(?m)^Bottom=\d+', f'Bottom={bottom}', content)
        content = re.sub(r'(?m)^Type=\d+',   'Type=1', content)

    # Hide Navigator / left panes for a clean equity-curve view
    if hide_navigator:
        content = re.sub(r'(?s)(\[Pane-32843\][^\[]{0,400}?)IsVisible=\d+', r'\g<1>IsVisible=0', content)
        content = re.sub(r'(?s)(\[Pane-32845\][^\[]{0,400}?)IsVisible=\d+', r'\g<1>IsVisible=0', content)
        content = re.sub(r'(?s)(\[BarState-Bar7\][^\[]{0,400}?)Visible=\d+', r'\g<1>Visible=0', content)

    ini_path.write_text(content, encoding="utf-16")

    return {
        "ok": True,
        "ini_path": str(ini_path),
        "tester_tab": tester_tab,
        "graph_tab_set": bool(re.search(rf'(?m)^TesterTab={tester_tab}$', content)),
        "window_set": window is not None,
    }
