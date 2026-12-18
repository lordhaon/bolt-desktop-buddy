# PyInstaller recipe for Bolt.exe:   pyinstaller bolt.spec --noconfirm
# Makes dist\Bolt\ (a folder app). The Inno Setup script (installer\bolt.iss) turns that into BoltSetup.exe.
# Voice models are NOT bundled: the setup wizard downloads them into %APPDATA%\Bolt\models if you want them.
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = [("skills/*.py", "skills"), ("media_watch.ps1", "."), ("send_alert.ps1", "."), ("bolt.ico", "."), ("PLUGINS.md", "."), ("THIRD_PARTY.md", "."), ("effects/*.png", "effects"), ("effects/effects.json", "effects"),
         ("effects/LICENSE-pixelfx.txt", "effects")]
binaries = []
hidden = [
    # built-in skills are loaded from files at runtime, so PyInstaller can't see what they import
    "psutil", "webbrowser", "difflib", "apps", "habits_core", "focus_mode", "bolt_menu", "ast", "operator", "string", "urllib.parse", "ctypes.wintypes",
    "reminders", "skills", "win32com.client", "win32cred", "win32timezone", "win32gui", "win32con", "pythoncom",
    "truststore", "qrcode", "setup_wizard", "modeldl", "send_with_bolt", "updater", "version",
    "calfeed", "hashlib", "subprocess", "win32api", "win32process", "routine_actions", "routine_triggers", "routine_dialogs", "shlex",
]
# plugins may use anything in Python's standard library, so all of it comes along (but not its tests and desktop toys)
SKIP = {"tkinter", "turtle", "turtledemo", "idlelib", "test", "lib2to3", "ensurepip", "venv", "distutils", "antigravity", "this", "msilib", "pydoc_data"}
for name in sorted(sys.stdlib_module_names - SKIP):
    if not name.startswith("_"):
        mods = collect_submodules(name, filter=lambda n: ".test" not in n and "idlelib" not in n)
        hidden += mods or [name]
hidden += ["plugins", "plugin_settings", "connections", "secrets_store", "paths", "fx",
           # loaded by built-in skills at runtime (email, pilot, calendar), so PyInstaller can't see them
           "mail_send", "pilot", "safety", "ollama_install", "websites", "hotwords", "discord_bot", "websockets.sync.client", "difflib", "sqlite3", "smtplib", "email.policy"]
# Pilot uses Windows' UI Automation through comtypes; its wrapper is made at build time (build.ps1) and comes along
import comtypes.client
comtypes.client.GetModule("UIAutomationCore.dll")
hidden += collect_submodules("comtypes")
for pkg in ("vosk", "faster_whisper", "ctranslate2", "onnxruntime", "av", "tokenizers"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hidden += h

a = Analysis(
    ["bot.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "PyQt5", "PyQt6", "torch", "tensorflow"],
    noarchive=False,
)
# Qt pieces Bolt never uses (software OpenGL, QML/Quick, PDF, translations): ~45 MB smaller
DROP = ("opengl32sw", "Qt6Quick", "Qt6Qml", "Qt6Pdf", "Qt6VirtualKeyboard", "PySide6\\translations",
        "PySide6/translations", "qtvirtualkeyboard", "qpdf")
a.binaries = [x for x in a.binaries if not any(d.lower() in x[0].lower() for d in DROP)]
a.datas = [x for x in a.datas if not any(d.lower() in x[0].lower() for d in DROP)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Bolt",
    icon="bolt.ico",
    console=False,
    upx=False,
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Bolt")
