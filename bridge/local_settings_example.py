# -------------------------------------------------------------------------
# LOCAL SETTINGS — your personal MT5 paths
#
# 1. Copy this file to  bridge/local_settings.py
# 2. Fill in YOUR two values below.
#
# bridge/local_settings.py is git-ignored, so your paths never get committed.
# (Or just run  `python configure.py`  in the repo root to generate it for you.)
# -------------------------------------------------------------------------

# Full path to your broker's terminal64.exe
# Example: r"C:\Program Files\YourBroker MetaTrader 5\terminal64.exe"
MT5_TERMINAL_PATH = r"C:\Program Files\YourBroker MetaTrader 5\terminal64.exe"

# Your MT5 data folder. You can paste EITHER:
#   - the 32-char hex ID  (e.g. "A1B2C3D4E5F6...."), or
#   - the full path        (C:\Users\<you>\AppData\Roaming\MetaQuotes\Terminal\<ID>)
# In MetaTrader 5:  File -> Open Data Folder.  The last folder name is the ID.
MT5_DATA_FOLDER = "PASTE_YOUR_32_CHAR_TERMINAL_ID_HERE"
