"""Explorer right-click entry, and the floating file your bot laser-scans before delivering it."""
import os
import sys
import winreg

import math

from PySide6.QtCore import QPoint, QPointF, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget

from paths import APP_DIR, DATA_DIR, FROZEN

HERE = str(DATA_DIR)          # where your files go (DM history, the menu icon)
KEY = r"Software\Classes\*\shell\BoltSend"

KINDS = {
    "Photo": {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".tif", ".tiff", ".raw"},
    "Video": {".mp4", ".mov", ".mkv", ".avi", ".webm", ".wmv"},
    "Song": {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"},
    "PDF": {".pdf"},
    "Document": {".doc", ".docx", ".odt", ".rtf", ".txt", ".md"},
    "Spreadsheet": {".xls", ".xlsx", ".csv", ".ods"},
    "Slides": {".ppt", ".pptx", ".odp"},
    "Archive": {".zip", ".7z", ".rar", ".tar", ".gz"},
    "Program": {".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jar", ".apk", ".msix", ".appx", ".scr"},
    "Code": {".py", ".html", ".css", ".json", ".c", ".cpp", ".cs", ".java", ".ts", ".rs", ".go"},
}
COLORS = {"Photo": "#3fa66b", "Video": "#c0504d", "Song": "#9b59b6", "PDF": "#d9534f", "Document": "#3b7dd8",
          "Spreadsheet": "#2e8b57", "Slides": "#e67e22", "Archive": "#b8860b", "Program": "#e74c3c", "Code": "#607d8b"}


def kind_of(path):
    ext = os.path.splitext(path)[1].lower()
    for k, exts in KINDS.items():
        if ext in exts:
            return k
    return "File"


# ---------------------------------------------------------------- Explorer right-click entry
def _pythonw():
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return w if os.path.exists(w) else exe


def _helper():
    """Program + arguments that hand files to the running bot."""
    if FROZEN:
        return sys.executable, "--send"
    return _pythonw(), f'"{os.path.join(APP_DIR, "send_with_bolt.py")}"'


def menu_command():
    exe, args = _helper()
    return f'"{exe}" {args} "%1"'


def menu_registered():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY + r"\command") as k:
            return winreg.QueryValueEx(k, None)[0] == menu_command()
    except OSError:
        return False


def _sendto_dir():
    return os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\SendTo")


def _remove_sendto():
    d = _sendto_dir()
    try:
        for f in os.listdir(d):
            if f.endswith(" (bot delivery).lnk"):
                os.remove(os.path.join(d, f))
    except OSError:
        pass


def _add_sendto(name, icon=None):
    """Right-click → Send to → <name>: also passes every selected file in one go."""
    _remove_sendto()
    import win32com.client
    sc = win32com.client.Dispatch("WScript.Shell").CreateShortcut(os.path.join(_sendto_dir(), f"{name} (bot delivery).lnk"))
    sc.TargetPath, sc.Arguments = _helper()
    sc.WorkingDirectory = HERE
    sc.Description = f"Send files to a friend with {name}"
    if icon:
        sc.IconLocation = icon
    sc.Save()


def register_menu(label, icon=None, name=None):
    if name:
        try:
            _add_sendto(name, icon)
        except Exception as e:
            print("send to menu:", e)
    """Adds "Send with <name>" to the right-click menu of every file (just for you, no admin needed).
    On Windows 11 it's under "Show more options"."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as k:
        winreg.SetValueEx(k, None, 0, winreg.REG_SZ, label)
        try:
            winreg.DeleteValue(k, "MultiSelectModel")      # older versions set this; plain entries show more reliably
        except OSError:
            pass
        if icon:
            winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, icon)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY + r"\command") as k:
        winreg.SetValueEx(k, None, 0, winreg.REG_SZ, menu_command())
    _tell_explorer()


def _tell_explorer():
    """Ask Explorer to drop its cached right-click menus so the change shows up right away."""
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)    # SHCNE_ASSOCCHANGED
    except Exception:
        pass


def unregister_menu():
    _remove_sendto()
    for sub in (KEY + r"\command", KEY):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
        except OSError:
            pass
    _tell_explorer()


# ---------------------------------------------------------------- the file being scanned
BEAM_LASER = ((255, 70, 70), (255, 60, 60))          # the robot's red laser (core, glow)
BEAM_MAGIC = ((255, 122, 217), (177, 140, 255))      # an animal's pink / violet magic
SPARKLE = ("#ffffff", "#ffd84a", "#ff9be6", "#b8a4ff", "#9ff3ff")


def star(p, x, y, r, color):
    """A little 4-point twinkle centred on (x, y)."""
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(x, y - r), QPointF(x + r * 0.28, y - r * 0.28), QPointF(x + r, y),
                             QPointF(x + r * 0.28, y + r * 0.28), QPointF(x, y + r), QPointF(x - r * 0.28, y + r * 0.28),
                             QPointF(x - r, y), QPointF(x - r * 0.28, y - r * 0.28)]))
    p.restore()
class FileTag(QWidget):
    """A floating file (or small stack of files) that your bot scans with a laser and then packs up."""

    def __init__(self, paths, scale):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.paths, self.s = paths, scale
        self.kind = kind_of(paths[0]) if len({kind_of(p) for p in paths}) == 1 else "File"
        self.setFixedSize(30 * scale, 34 * scale)
        self.t, self.amount, self.target = 0, 0.0, 1.0
        self.scan = None          # (fraction down the page 0..1, global eye point) while being scanned
        self.checked = False
        self.magic = False        # animals: sparkly magic beam + a gold star instead of a red laser + green tick
        self.timer = QTimer(self, interval=33, timeout=self._tick)

    def show_at(self, gx, gy):
        """Centre on global (gx, gy), kept inside the screen."""
        scr =QApplication.screenAt(QPoint(int(gx), int(gy))) or QApplication.primaryScreen()
        a = scr.availableGeometry()
        x = max(a.left() + 4, min(int(gx - self.width() / 2), a.right() - self.width() - 4))
        y = max(a.top() + 4, min(int(gy - self.height() / 2), a.bottom() - self.height() - 4))
        self.move(x, y)
        self.show()
        self.raise_()
        self.timer.start()

    def doc_rect(self):
        s = self.s
        return QRect(int(7 * s), int(3 * s), int(16 * s), int(21 * s))

    def fold(self):
        """Shrink away (packed into the parcel), then disappear."""
        self.target = 0.0

    def _tick(self):
        self.t += 1
        self.amount += (self.target - self.amount) * 0.25
        if self.target == 0 and self.amount < 0.04:
            self.timer.stop()
            self.hide()
            self.deleteLater()
            return
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        s = self.s
        r = self.doc_rect()
        p.save()
        k = max(0.01, self.amount)
        c = r.center()
        p.translate(c.x(), c.y() + (1 - k) * 8 * s)
        p.scale(k, k)
        p.translate(-c.x(), -c.y())
        bob = int(round(2 * s * (0.5 + 0.5 * math.sin(self.t * 0.08)))) if not self.scan else 0
        r = r.translated(0, bob)
        for i in reversed(range(min(3, len(self.paths)))):          # stacked pages for several files
            q = r.translated(i * 2 * s, -i * 2 * s)
            self._page(p, q, back=i > 0)
        col = QColor(COLORS.get(self.kind, "#8a94a6"))
        band = QRect(r.left(), int(r.top() + 11 * s), r.width(), int(5 * s))
        p.fillRect(band, col)
        f = QFont("Segoe UI", max(6, int(2.6 * s)))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("white"))
        label = os.path.splitext(self.paths[0])[1][1:].upper()[:4] if len(self.paths) == 1 else f"×{len(self.paths)}"
        p.drawText(band, Qt.AlignCenter, label or "FILE")
        if self.checked and self.magic:                               # gold star: checked by magic
            star(p, r.left() + 6 * s, r.top() + 6 * s, 3.2 * s, QColor("#ffd84a"))
        elif self.checked:                                            # green tick: scanned
            pen = QPen(QColor("#3ddc84"))
            pen.setWidthF(1.6 * s)
            p.setPen(pen)
            p.drawPolyline(QPolygonF([QPointF(r.left() + 4 * s, r.top() + 6 * s), QPointF(r.left() + 7 * s, r.top() + 9 * s),
                                      QPointF(r.left() + 12 * s, r.top() + 3 * s)]))
        p.restore()
        if self.scan and self.amount > 0.9:
            frac, eye = self.scan
            sy = r.top() + frac * r.height()
            ex, ey = eye.x() - self.x(), eye.y() - self.y()
            near_x = r.left() if ex < r.left() else r.right()
            fan = QPolygonF([QPointF(ex, ey), QPointF(near_x, sy - 2.5 * s), QPointF(near_x, sy + 2.5 * s)])
            core, glow = BEAM_MAGIC if self.magic else BEAM_LASER
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(*glow, 60))
            p.drawPolygon(fan)
            pen = QPen(QColor(*core, 230))
            pen.setWidthF(max(1.0, 0.6 * s))
            p.setPen(pen)
            p.drawLine(QPointF(ex, ey), QPointF(near_x, sy))
            p.fillRect(QRect(r.left() - s, int(sy - 0.5 * s), r.width() + 2 * s, max(1, int(s))), QColor(*core, 220))
            p.fillRect(QRect(r.left(), int(sy - 2 * s), r.width(), int(4 * s)), QColor(*glow, 45))
            if self.magic:                                            # twinkles dancing along the magic line
                for k in range(6):
                    x = r.left() + ((self.t * 5 + k * 37) % max(1, r.width()))
                    y = sy + math.sin(self.t * 0.4 + k * 1.7) * 2.5 * s
                    size = (0.8 + 0.6 * abs(math.sin(self.t * 0.3 + k))) * s
                    star(p, x, y, size, QColor(SPARKLE[k % len(SPARKLE)]))

    def _page(self, p, r, back=False):
        s = self.s
        fold = int(5 * s)
        poly = QPolygonF([QPointF(r.left(), r.top()), QPointF(r.right() - fold, r.top()), QPointF(r.right(), r.top() + fold),
                          QPointF(r.right(), r.bottom()), QPointF(r.left(), r.bottom())])
        pen = QPen(QColor("#2b2f36"))
        pen.setWidthF(max(1.0, 0.7 * s))
        p.setPen(pen)
        p.setBrush(QColor("#d9dee6") if back else QColor("#ffffff"))
        p.drawPolygon(poly)
        p.setBrush(QColor("#c9d0da"))
        p.drawPolygon(QPolygonF([QPointF(r.right() - fold, r.top()), QPointF(r.right() - fold, r.top() + fold),
                                 QPointF(r.right(), r.top() + fold)]))
        if not back:
            p.setPen(Qt.NoPen)
            for i, w in enumerate((10, 12, 8)):
                p.fillRect(QRect(int(r.left() + 2 * s), int(r.top() + (3 + i * 2.2) * s), int(min(w, 11) * s), max(1, int(0.8 * s))),
                           QColor("#b7c0cc"))
            for i, w in enumerate((12, 9, 11)):
                p.fillRect(QRect(int(r.left() + 2 * s), int(r.top() + (17.5 + i * 1.6) * s), int(w * s), max(1, int(0.7 * s))),
                           QColor("#b7c0cc"))
