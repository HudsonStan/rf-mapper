"""RF-mapper – lokální editor map pokrytí."""

import sys
from pathlib import Path

APP_NAME = "RF-mapper"
APP_ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
LICENSE_FILE = APP_ROOT / "LICENSE"
__version__ = "2.0.0"
DEFAULT_FLOOR_NAME = "Hlavní podklad"
