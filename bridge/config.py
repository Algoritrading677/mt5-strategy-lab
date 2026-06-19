"""
Configuration Module.

This file contains NO personal paths and is safe to commit.

Your MT5 paths are loaded, in this order:
    1. Environment variables  MT5_TERMINAL_PATH  and  MT5_DATA_FOLDER
    2. bridge/local_settings.py   (copy it from local_settings_example.py)

The easiest way to create local_settings.py is to run, from the repo root:
    python configure.py
which auto-detects your MetaTrader 5 installation.

local_settings.py is git-ignored, so your personal paths never get committed.
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional, Tuple


# ---------------------------------------------------------------------------
# Load user-provided values (never hard-coded here)
# ---------------------------------------------------------------------------
def _load_user_values() -> Tuple[Optional[str], Optional[str]]:
    terminal = os.environ.get("MT5_TERMINAL_PATH")
    data = os.environ.get("MT5_DATA_FOLDER")

    if not terminal or not data:
        try:
            from . import local_settings as ls  # type: ignore
            terminal = terminal or getattr(ls, "MT5_TERMINAL_PATH", None)
            data = data or getattr(ls, "MT5_DATA_FOLDER", None)
        except Exception:
            pass

    return terminal, data


def _resolve_data_folder(value: str) -> Path:
    """Accept a full path OR a bare 32-char terminal ID and return a full path."""
    p = Path(value)
    if p.exists() and p.is_dir():
        return p
    looks_like_id = (os.sep not in value) and ("/" not in value) and (len(value) >= 16)
    if looks_like_id:
        appdata = os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))
        return Path(appdata) / "MetaQuotes" / "Terminal" / value
    return p


# ---------------------------------------------------------------------------
# Config object
# ---------------------------------------------------------------------------
@dataclass
class Config:
    """All paths the bridge needs. Build it with get_config()."""

    mt5_terminal_path: Path
    mt5_data_folder: Path
    mt5_metaeditor_path: Path = field(default=None)   # derived if None
    mql5_experts_folder: Path = field(default=None)   # derived if None
    generated_subfolder: str = "AIGenerated"

    def __post_init__(self):
        self.mt5_terminal_path = Path(self.mt5_terminal_path)
        self.mt5_data_folder = Path(self.mt5_data_folder)

        if self.mt5_metaeditor_path is None:
            self.mt5_metaeditor_path = self.mt5_terminal_path.parent / "metaeditor64.exe"
        else:
            self.mt5_metaeditor_path = Path(self.mt5_metaeditor_path)

        if self.mql5_experts_folder is None:
            self.mql5_experts_folder = self.mt5_data_folder / "MQL5" / "Experts"
        else:
            self.mql5_experts_folder = Path(self.mql5_experts_folder)

    @property
    def generated_folder(self) -> Path:
        return self.mql5_experts_folder / self.generated_subfolder

    def validate(self) -> dict:
        return {
            "terminal_exists": self.mt5_terminal_path.exists(),
            "metaeditor_exists": self.mt5_metaeditor_path.exists(),
            "data_folder_exists": self.mt5_data_folder.exists(),
            "experts_folder_exists": self.mql5_experts_folder.exists(),
            "terminal_path": str(self.mt5_terminal_path),
            "metaeditor_path": str(self.mt5_metaeditor_path),
            "data_folder": str(self.mt5_data_folder),
            "experts_folder": str(self.mql5_experts_folder),
            "generated_folder": str(self.generated_folder),
        }

    def ensure_generated_folder(self) -> Path:
        self.generated_folder.mkdir(parents=True, exist_ok=True)
        return self.generated_folder


_CONFIG_SINGLETON: Optional[Config] = None


class ConfigError(RuntimeError):
    pass


def get_config(refresh: bool = False) -> Config:
    """Build (and cache) the Config from env vars or local_settings.py."""
    global _CONFIG_SINGLETON
    if _CONFIG_SINGLETON is not None and not refresh:
        return _CONFIG_SINGLETON

    terminal, data = _load_user_values()
    if not terminal or not data:
        raise ConfigError(
            "MetaTrader 5 paths are not configured yet. Do ONE of these:\n"
            "  1) Run  python configure.py  in the repo root (auto-detects MT5), or\n"
            "  2) Copy  bridge/local_settings_example.py  to  bridge/local_settings.py  and edit it, or\n"
            "  3) Set the environment variables MT5_TERMINAL_PATH and MT5_DATA_FOLDER."
        )

    _CONFIG_SINGLETON = Config(
        mt5_terminal_path=Path(terminal),
        mt5_data_folder=_resolve_data_folder(data),
    )
    return _CONFIG_SINGLETON
