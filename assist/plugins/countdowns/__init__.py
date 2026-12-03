"""Countdowns: a page for Bolt Assist with how many days until the dates you care about (birthdays, holidays, a trip).

A page with PHONE_KIND = "display" gets its own tab on the display, next to Reminders, Today and Home. This one needs
nothing from the PC once it's there: the dates come inside the page, so it keeps counting with the PC off.
"""
import json
import re
from datetime import date

NAME = "Countdowns"
PAGE = "Countdowns"
ICON = "⏳"
DESCRIPTION = "Days until the dates you pick, on the Bolt Assist display."
EXAMPLES = []
VERSION = "1.0.0"
AUTHOR = "Bolt"
NEEDS = "2.5.0"
PHONE_KIND = "display"
PHONE_OFFLINE = True
PATTERN = re.compile(r"(?!)")

SETTINGS = [
    {"key": "dates", "type": "multiline", "label": "One per line: what = when",
     "placeholder": "Halloween = 10-31\nBeach trip = 2027-07-04",
     "help": "Month-day (like 12-25) comes round every year; a full date (2027-07-04) is once."},
]
DEFAULT = "New Year's Day = 01-01\nHalloween = 10-31"
LINE = re.compile(r"^\s*(.{1,40}?)\s*=\s*(?:(\d{4})-)?(\d{1,2})-(\d{1,2})\s*$")


def run(text, match, ctx):
    return None


def _dates(ctx):
    out = []
    for line in str(ctx.settings.get("dates") or DEFAULT).splitlines()[:12]:
        m = LINE.match(line)
        if not m:
            continue
        y, mo, d = m.group(2), int(m.group(3)), int(m.group(4))
        try:
            date(int(y) if y else 2000, mo, d)            # 2000 was a leap year, so 02-29 is allowed every year
        except ValueError:
            continue
        out.append({"name": m.group(1), "y": int(y) if y else 0, "m": mo, "d": d})
    return out


PAGE_HTML = """<!doctype html><html><head><style>
body{margin:0;padding:12px 14px;font-family:sans-serif}
h1{font:bold 15px monospace;letter-spacing:.06em;color:var(--head,var(--accent));margin:0 0 10px}
.c{display:flex;align-items:center;gap:14px;background:var(--field);border:1px solid var(--line);border-radius:12px;padding:10px 14px;margin-bottom:8px}
.n{font:bold 34px sans-serif;min-width:70px;text-align:center;color:var(--text)}
.u{display:block;font:12px sans-serif;color:var(--muted)}
.t{font-size:19px;color:var(--text)}.w{font-size:13px;color:var(--muted)}
.today{border-color:var(--accent)}.today .n{color:var(--accent)}
.e{color:var(--muted);font-size:16px}
</style></head><body><h1>⏳ COUNTDOWNS</h1><div id="l"></div>
<script>
var DATES=__DATES__,l=document.getElementById('l');
function next(x,now){var t=new Date(now.getFullYear(),now.getMonth(),now.getDate());
 if(x.y){return new Date(x.y,x.m-1,x.d)}var d=new Date(t.getFullYear(),x.m-1,x.d);if(d<t)d=new Date(t.getFullYear()+1,x.m-1,x.d);return d}
function draw(){var now=new Date(),t0=new Date(now.getFullYear(),now.getMonth(),now.getDate());
 var rows=DATES.map(function(x){var d=next(x,now);return {x:x,d:d,n:Math.round((d-t0)/864e5)}}).filter(function(r){return r.n>=0}).sort(function(a,b){return a.n-b.n});
 l.innerHTML='';if(!rows.length){l.innerHTML='<div class="e">Nothing to count down to. Add dates in the plugin\\'s settings on the PC.</div>';return}
 rows.forEach(function(r){var c=document.createElement('div');c.className='c'+(r.n==0?' today':'');
  var n=document.createElement('div');n.className='n';n.textContent=r.n==0?'🎉':r.n;var u=document.createElement('span');u.className='u';u.textContent=r.n==0?'today':r.n==1?'day':'days';n.appendChild(u);
  var t=document.createElement('div');var a=document.createElement('div');a.className='t';a.textContent=r.x.name;var b=document.createElement('div');b.className='w';
  b.textContent=r.d.toLocaleDateString(undefined,{weekday:'short',month:'short',day:'numeric',year:r.x.y?'numeric':undefined});t.appendChild(a);t.appendChild(b);
  c.appendChild(n);c.appendChild(t);l.appendChild(c)})}
draw();setInterval(draw,60000);
</script></body></html>"""


def phone_page(ctx):
    return PAGE_HTML.replace("__DATES__", json.dumps(_dates(ctx)).replace("<", "\\u003c"))


def phone_call(name, data, ctx):
    return None
