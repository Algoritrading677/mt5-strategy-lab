"""Inspect MT5 tab controls (broker-agnostic). Run while MetaTrader 5 is open.

Finds the terminal by window class (MetaQuotes::MetaTrader::5.00). Optionally pass
a title substring:  python debug_tabs.py MiBroker
"""
import sys
import ctypes
import win32gui
import win32api

ctypes.windll.user32.SetProcessDPIAware()
TCM_GETCOUNT = 0x1304

title_filter = sys.argv[1] if len(sys.argv) > 1 else None

mt5 = [None]
def find_mt5(h, _):
    try:
        if not win32gui.IsWindowVisible(h):
            return
        cls = win32gui.GetClassName(h)
        txt = win32gui.GetWindowText(h)
        if "MetaTrader" in cls or (title_filter and title_filter.lower() in txt.lower()):
            mt5[0] = h
    except Exception:
        pass
win32gui.EnumWindows(find_mt5, None)
print("MT5 hwnd:", mt5[0])
if not mt5[0]:
    sys.exit()

def walk(h, _):
    try:
        cls = win32gui.GetClassName(h)
        txt = win32gui.GetWindowText(h)
        rect = win32gui.GetWindowRect(h)
        enabled = win32gui.IsWindowEnabled(h)
        if "ControlBar" in cls or cls == "SysTabControl32":
            count = win32api.SendMessage(h, TCM_GETCOUNT, 0, 0) if cls == "SysTabControl32" else ""
            print(f"  {cls:<50} txt={txt!r:<25} tabs={count} enabled={enabled} rect={rect}")
    except Exception:
        pass
win32gui.EnumChildWindows(mt5[0], walk, None)
