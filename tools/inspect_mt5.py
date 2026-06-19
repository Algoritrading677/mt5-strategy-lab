"""Dump MT5 child windows (broker-agnostic). Run while MetaTrader 5 is open.

Finds the terminal by window class (MetaQuotes::MetaTrader::5.00), so it works
on any broker. Optionally pass a title substring:  python inspect_mt5.py MiBroker
"""
import sys
import win32gui

title_filter = sys.argv[1] if len(sys.argv) > 1 else None

mt5 = [None]
def cb(h, _):
    try:
        if not win32gui.IsWindowVisible(h):
            return
        cls = win32gui.GetClassName(h)
        txt = win32gui.GetWindowText(h)
        if "MetaTrader" in cls or (title_filter and title_filter.lower() in txt.lower()):
            mt5[0] = h
    except Exception:
        pass
win32gui.EnumWindows(cb, None)
print("MT5 hwnd:", mt5[0])

if mt5[0]:
    def child_cb(h, _):
        try:
            cls = win32gui.GetClassName(h)
            txt = win32gui.GetWindowText(h)
            rc = win32gui.GetWindowRect(h)
            if cls not in ("Static", "", "tooltips_class32"):
                print("  class=%-30s text=%-20s rect=%s" % (cls, txt[:20], rc))
        except Exception:
            pass
    win32gui.EnumChildWindows(mt5[0], child_cb, None)
