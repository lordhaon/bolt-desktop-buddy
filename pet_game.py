"""The pet game on the PC: you earn XP by spending time with him, and he wears the same hat as on the phone.
What's shared, and how, is in pet_core.py. The needs, mini-games, food and decorations are on the phone.
"""
import math
import time

from PySide6.QtGui import QActionGroup, QColor

import pet_core

# what earns XP here: how much, and how many seconds before the same thing earns again
XP = {"click": (1, 20), "chat": (2, 15), "trick": (3, 20), "play": (2, 20), "reminder": (4, 5)}

OUT, WHITE = QColor("#1a1320"), QColor("#ffffff")
GOLD, GOLD_D, RED, BLUE, BLUE_D = (QColor(c) for c in ("#ffd84a", "#c9962a", "#e0533d", "#3a8fd1", "#25608f"))
PINK, PINK_D, GREEN, DARK, CYAN, BLUSH = (QColor(c) for c in ("#ff7ab8", "#d94a8c", "#5fb35a", "#3a3f4c", "#7df9ff", "#ffe9f2"))


def head(kind, pose):
    """Where a hat sits: the middle and top of the head, in the 18x22 grid (as on the phone, PetArt.kt)."""
    sit, splat = pose.get("legs") == "sit", pose.get("legs") == "splat"
    if kind == "orbit":
        return 9, 3 + (4 if sit else 6 if splat else 2 + round(math.sin(pose.get("t", 0) * 0.1)))
    x, y, y_splat = {"scout": (11, 2, 2), "kettle": (9, 4, 5), "gyro": (9, 2, 2), "crab": (9, 4, 6), "tele": (9, 4, 7),
                     "bunny": (9, 4, 4), "frog": (9, 2, 2)}.get(kind, (9, 3, 3))
    return x, y_splat if splat else y


def draw_hat(p, s, pose, kind, hat):
    """In the buddy's own space, right after draw_robot."""
    hx, hy = head(kind, pose)
    hy += pose.get("by", 0)

    def px(x, y, w=1, h=1, c=OUT):
        x0, y0 = round((hx + x) * s), round((hy + y) * s)
        p.fillRect(x0, y0, max(1, round((hx + x + w) * s) - x0), max(1, round((hy + y + h) * s) - y0), c)

    if hat == "party":
        for i, w in enumerate((1, 2, 3, 4, 5)):
            px(-w / 2 - 1, i - 5, w + 2)
            px(-w / 2, i - 5, w, 1, PINK if i % 2 == 0 else GOLD)
        px(-1, -7, 2, 2, CYAN)
    elif hat == "cap":
        px(-4, -3, 8, 4)
        px(-3, -2, 6, 2, BLUE)
        px(-3, -1, 6, 1, BLUE_D)
        px(3, 0, 5, 2)
        px(3, 0, 4, 1, BLUE)
    elif hat == "top":
        px(-4, -7, 8, 8)
        px(-3, -6, 6, 6, DARK)
        px(-3, -2, 6, 1, RED)
        px(-6, 0, 12, 2)
        px(-5, 0, 10, 1, DARK)
    elif hat == "crown":
        px(-5, -4, 10, 5)
        for x in (-4, -1, 2):
            px(x, -4, 2, 2, GOLD)
        px(-4, -2, 8, 2, GOLD)
        px(-4, 0, 8, 1, GOLD_D)
        px(-3, -1, 1, 1, RED)
        px(0, -1, 1, 1, BLUE)
        px(2, -1, 1, 1, GREEN)
    elif hat == "flower":
        px(2, -3, 5, 5)
        px(3, -3, 3, 5, WHITE)
        px(2, -2, 5, 3, WHITE)
        px(4, -1, 1, 1, GOLD)
        px(3, -2, 1, 1, BLUSH)
    elif hat == "bow":
        px(-6, -5, 3, 7)
        px(-4, -4, 8, 5)
        px(3, -5, 3, 7)
        px(-5, -4, 2, 5, PINK)
        px(-3, -3, 2, 3, PINK)
        px(1, -3, 2, 3, PINK)
        px(3, -4, 2, 5, PINK)
        px(-1, -3, 2, 3, PINK_D)


class PetMixin:
    """Needs init_sharing first: the pet lives in self.sync_state["pet"], saved with it in sync.json."""

    def init_pet(self):
        self._pet_dev = self.cfg["link_id"][:16].lower()
        self._xp_at = {}
        self._pet_level, self._pet_hat = self.pet_status()[0], self.pet_hat()

    @property
    def pet(self):
        return self.sync_state["pet"]

    def pet_status(self):
        return pet_core.status(self.pet)

    def pet_hat(self):
        return pet_core.hat(self.sync_state["pet"]) if hasattr(self, "sync_state") else ""

    def earn_xp(self, what):
        if not hasattr(self, "_xp_at"):
            return
        xp, rest = XP[what]
        now = time.monotonic()
        if now - self._xp_at.get(what, -1e9) < rest:
            return
        self._xp_at[what] = now
        level = pet_core.earn(self.pet, self._pet_dev, xp)
        self._save_sync()
        if level:
            self._celebrate(level)

    def pet_changed(self):
        """After a sync: show what came from the other device."""
        level, hat = self.pet_status()[0], self.pet_hat()
        if level > self._pet_level:
            self._celebrate(level, f"We made it to level {level}!")
        elif hat != self._pet_hat:
            self.say("Hat change! How do I look?" if hat else "Hat's off!", 3)
        self._pet_level, self._pet_hat = level, hat
        self.update()

    def _celebrate(self, level, text=""):
        self._pet_level = level
        self.spawn("sparks", 14)
        if not self.task_active and self.state in ("idle", "walk", "sit"):
            self.set_state("wave", 70)
        self.say(text or f"Level {level}! I got {10 * level} coins!", 5)

    def choose_hat(self, key):
        item = next((h for h in pet_core.HATS if h[0] == key), None)
        if key and key not in self.pet["own"]:
            if not item or not pet_core.buy(self.pet, self._pet_dev, key, item[3]):
                return self.say("We can't afford that one yet. Play with me and we'll get there!", 4)
        pet_core.wear(self.pet, key, int(time.time() * 1000))
        self._pet_hat = self.pet_hat()
        self._save_sync()
        self.update()
        self.say(f"How do I look? {item[2]}" if item else "Hat's off!", 3)

    def build_pet_menu(self, menu):
        """Filled in each time it opens, so it's always up to date."""
        group = QActionGroup(menu)

        def fill():
            menu.clear()
            level, into, need, coins = self.pet_status()
            for text in (f"Level {level}", f"{into} of {need} XP to level {level + 1}", f"🪙 {coins} coins"):
                menu.addAction(text).setEnabled(False)
            menu.addSection("Hats")
            worn = pet_core.hat(self.pet)
            for key, label, emoji, price in [("", "No hat", "", 0)] + pet_core.HATS:
                mine = not key or key in self.pet["own"]
                a = menu.addAction(f"{emoji}  {label}".strip() + ("" if mine else f"  ({price} coins)"))
                a.setCheckable(mine)
                a.setChecked(mine and key == worn)
                a.setEnabled(mine or coins >= price)
                group.addAction(a)
                a.triggered.connect(lambda _=False, k=key: self.choose_hat(k))
        menu.aboutToShow.connect(fill)
        fill()
