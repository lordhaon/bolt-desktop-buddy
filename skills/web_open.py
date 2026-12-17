"""Open a website or switch to its tab: "open Jellyfin in Chrome", "in Chrome, open Jellyfin", "go to YouTube".

A tab that's already open is brought to the front. Otherwise the site comes from your bookmarks and history (websites.py),
or the address you said. Plain "open X" is only for sites when there's no app called X (apps come first).
"""
import re

NAME = "Websites"
DESCRIPTION = "Opens sites you use, or switches to their tab if it's open (from your bookmarks and history)."
EXAMPLES = ["open Jellyfin in Chrome", "in Chrome, open YouTube", "go to github", "switch to the Jellyfin tab"]
PRIORITY = 45

_VERB = r"(?:open|go\s+to|pull\s+up|bring\s+up|show(?:\s+me)?|switch\s+to|take\s+me\s+to|load|visit|launch|start)"
_ASK = r"(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?"
_B = r"(?P<b{n}>chrome|google\s+chrome|edge|microsoft\s+edge|firefox|brave|opera|vivaldi|the\s+browser|my\s+browser|a\s+(?:new\s+)?tab)"
PATTERN = re.compile(
    rf"^(?:hey\s+\w+,?\s+)?(?:in|on|using|with)\s+{_B.format(n=1)}[,\s]+{_ASK}{_VERB}\s+(?:up\s+)?(?:the\s+|my\s+)?(?P<q1>.+?)(?:\s+tab)?(?:\s+for\s+me)?(?:\s+please)?[.!?]*$"
    rf"|^(?:hey\s+\w+,?\s+)?{_ASK}(?P<v>{_VERB})\s+(?:up\s+)?(?:the\s+|my\s+)?(?P<q2>.+?)(?:\s+tab)?(?:\s+(?:in|on|using|with)\s+{_B.format(n=2)})?(?:\s+for\s+me)?(?:\s+please)?[.!?]*$",
    re.I)


def _parts(match):
    q = (match.group("q1") or match.group("q2") or "").strip(" ,.")
    said = match.group("b1") or match.group("b2") or ""
    return q, said


def wanted(text, match, ctx):
    q, said = _parts(match)
    if not q or re.fullmatch(r"(?:it|that|this|them|(?:the\s+|your\s+|my\s+)?(?:menu|settings))", q, re.I):
        return False
    import websites
    if said or websites.looks_like_address(q):
        return True
    verb = (match.group("v") or "").lower()
    if re.match(r"go\s+to|switch\s+to|take\s+me\s+to|visit|load", verb):
        return True
    apps = getattr(ctx.bot, "apps", None) or []
    import apps as applib
    return bool(apps) and applib.find_app(q, apps) is None          # an app called that comes first


def run(text, match, ctx):
    import websites
    import safety
    q, said = _parts(match)
    browser = websites.browser_key(said)
    where = {"chrome": "Chrome", "edge": "Edge", "brave": "Brave", "firefox": "Firefox", "opera": "Opera", "vivaldi": "Vivaldi"}.get(browser, "")
    new_tab = bool(re.search(r"new\s+tab", said or "", re.I))
    if not new_tab:
        tab = websites.find_tab(q, browser)
        if tab:
            websites.select_tab(tab)
            safety.log_action("web", f"switched to the tab {tab['name']}", "you")
            return f"🌐 Here's your {tab['name'].split(' - ')[0]} tab."
    if websites.looks_like_address(q):
        websites.open_url(q.replace(" ", ""), browser)
        return f"🌐 Opening {q}" + (f" in {where}." if where else ".")
    site = websites.find_site(q)
    if site:
        title, url = site
        websites.open_url(url, browser)
        safety.log_action("web", f"opened {url}", "you")
        return f"🌐 Opening {title}" + (f" in {where}." if where else ".")
    if said:
        return (f"I couldn't find {q} in your bookmarks or history. Say its address, like \"open jellyfin.example.com in "
                f"{where or 'Chrome'}\", or visit it once and I'll remember.")
    return None                                                  # not a site either: "open X" goes on to the apps
