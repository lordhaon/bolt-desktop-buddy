"""Where things live.

Running from the project folder (python bot.py): everything stays right here, like always.
Installed (the packaged Bolt.exe): the program's own files are read-only next to the exe, and your settings,
reminders, messages, skills data and downloaded voice models go in %APPDATA%\\Bolt.
"""
import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))     # bundled code + resources
DATA_DIR = (Path(os.environ.get("APPDATA") or Path.home()) / "Bolt") if FROZEN else APP_DIR
DATA_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR = DATA_DIR / "models"
USER_SKILLS_DIR = DATA_DIR / "skills"


def launch_command():
    """How to start Bolt (for "Start with Windows", the right-click menu and restarts)."""
    if FROZEN:
        return [sys.executable]
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    return [str(pyw if pyw.exists() else exe), str(APP_DIR / "bot.py")]


def quoted(cmd):
    return " ".join(f'"{c}"' for c in cmd)
