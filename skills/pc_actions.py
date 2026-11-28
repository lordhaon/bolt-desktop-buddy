"""Small PC actions: lock the screen, take a screenshot, open Task Manager or Settings."""
import ctypes
import os
import re
import subprocess

from skills import clean

NAME = "PC actions"
DESCRIPTION = "Lock the PC, take a screenshot, open Task Manager / Settings / Downloads."
EXAMPLES = ["lock my pc", "take a screenshot", "open task manager", "open my downloads", "open settings"]
PATTERN = re.compile(r"\b(?:lock (?:my |the )?(?:pc|computer|screen|workstation)|screen ?shot|snip|"
                     r"task manager|open (?:my |the )?(?:downloads|documents|pictures|desktop) (?:folder)?|"
                     r"open (?:windows )?settings)\b", re.I)
PRIORITY = 25


def run(text, match, ctx):
    t = clean(text).lower()
    if re.search(r"\block\b", t):
        ctypes.windll.user32.LockWorkStation()
        return "🔒 Locked. I'll guard the desk."
    if re.search(r"screen ?shot|snip", t):
        os.startfile("ms-screenclip:")
        return "📸 Drag over what you want to capture."
    if "task manager" in t:
        subprocess.Popen(["taskmgr.exe"])
        return "Opening Task Manager."
    m = re.search(r"\b(downloads|documents|pictures|desktop)\b", t)
    if m:
        os.startfile(os.path.join(os.path.expanduser("~"), m.group(1).title()))
        return f"📁 Opening {m.group(1).title()}."
    if "settings" in t:
        os.startfile("ms-settings:")
        return "⚙️ Opening Settings."
    return None
