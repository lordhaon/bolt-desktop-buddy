"""Open a web / YouTube / maps / Wikipedia search in your browser."""
import re
import urllib.parse
import webbrowser

from skills import clean

NAME = "Web search"
DESCRIPTION = "Searches Google, YouTube, Maps or Wikipedia in your browser."
EXAMPLES = ["search for cheap flights to Denver", "google how to fix a leaky faucet", "youtube lofi beats",
            "look up Nikola Tesla on wikipedia", "find pizza near me on maps"]
PATTERN = re.compile(r"\b(?:search|google|look up|youtube|wikipedia|on maps|directions to)\b", re.I)
PRIORITY = 55

SITES = {
    "youtube": ("YouTube", "https://www.youtube.com/results?search_query="),
    "wikipedia": ("Wikipedia", "https://en.wikipedia.org/w/index.php?search="),
    "maps": ("Google Maps", "https://www.google.com/maps/search/"),
    "web": ("Google", "https://www.google.com/search?q="),
}


def run(text, match, ctx):
    t = clean(text).strip(" ?!.")
    site = "web"
    for key in ("youtube", "wikipedia", "maps"):
        if re.search(rf"\b(?:on |in |at )?{key}\b", t, re.I):
            site = key
    if re.search(r"\bdirections to\b|\bnear me\b", t, re.I) and site == "web":
        site = "maps"
    q = re.sub(r"^(?:search(?: the web| online| google| youtube| wikipedia| maps)?(?: for)?|google|look up|youtube|"
               r"find(?: me)?|show me|get(?: me)?)\s+", "", t, flags=re.I)
    q = re.sub(r"\s+(?:on|in|at|using)\s+(?:youtube|wikipedia|google|google maps|maps)$", "", q, flags=re.I)
    q = re.sub(r"^(?:youtube|wikipedia|maps)\s+(?:for\s+)?", "", q, flags=re.I).strip()
    if not q or q.lower() == t.lower() and not re.match(r"^(?:search|google|look up|youtube)", t, re.I):
        return None                     # "I watched a youtube video" … not a search request
    name, base = SITES[site]
    webbrowser.open(base + urllib.parse.quote_plus(q))
    return f"🔎 Searching {name} for “{q}”."
