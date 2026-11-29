"""Which buddies count as robots (lasers, jets, tech theme, robot voice). Everything else is an animal (magic, forest)."""
ROBOT_KINDS = ("robot", "scout", "kettle", "gyro", "orbit", "crab", "tele")


def is_robot(look):
    return ((look or {}).get("animal") or "robot") in ROBOT_KINDS

# what panels, menus and portals can look like (painted in themes.py; Theme.kt on the phone)
THEMES = ("tech", "forest", "mushroom", "ocean", "galaxy")
