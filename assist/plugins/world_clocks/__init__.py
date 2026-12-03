"""World clocks: a page for Bolt Assist with the time in other places, and whether it's day or night there.

A page with PHONE_KIND = "display" gets its own tab on the display. The places come inside the page and the display
works out their times itself, so it keeps going with the PC off.
"""
import json
import re

NAME = "World clocks"
PAGE = "World clocks"
ICON = "🌍"
DESCRIPTION = "The time in other places, on the Bolt Assist display."
EXAMPLES = []
VERSION = "1.0.0"
AUTHOR = "Bolt"
NEEDS = "2.5.0"
PHONE_KIND = "display"
PHONE_OFFLINE = True
PATTERN = re.compile(r"(?!)")

SETTINGS = [
    {"key": "places", "type": "multiline", "label": "One per line: name = time zone",
     "placeholder": "London = Europe/London\nTokyo = Asia/Tokyo",
     "help": "Time zones are names like America/Denver or Australia/Sydney."},
]
DEFAULT = "London = Europe/London\nTokyo = Asia/Tokyo\nSydney = Australia/Sydney"
LINE = re.compile(r"^\s*(.{1,30}?)\s*=\s*([A-Za-z_]+(?:/[A-Za-z0-9_+\-]+){0,2})\s*$")


def run(text, match, ctx):
    return None


def _places(ctx):
    out = []
    for line in str(ctx.settings.get("places") or DEFAULT).splitlines()[:8]:
        m = LINE.match(line)
        if m:
            out.append({"name": m.group(1), "tz": m.group(2)})
    return out


PAGE_HTML = """<!doctype html><html><head><style>
body{margin:0;padding:12px 14px;font-family:sans-serif}
h1{font:bold 15px monospace;letter-spacing:.06em;color:var(--head,var(--accent));margin:0 0 10px}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:8px}
.c{background:var(--field);border:1px solid var(--line);border-radius:12px;padding:10px 12px}
.p{font-size:15px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.t{font:bold 26px sans-serif;color:var(--text);margin:2px 0;white-space:nowrap}
.d{font-size:13px;color:var(--muted)}.bad{color:var(--muted);font-size:14px}
</style></head><body><h1>🌍 WORLD CLOCKS</h1><div class="g" id="g"></div>
<script>
var PLACES=__PLACES__,g=document.getElementById('g'),cells=[];
PLACES.forEach(function(p){var c=document.createElement('div');c.className='c';c.innerHTML='<div class="p"></div><div class="t"></div><div class="d"></div>';
 c.firstChild.textContent=p.name;g.appendChild(c);cells.push([p,c])});
if(!PLACES.length)g.innerHTML='<div class="bad">Add places in the plugin\\'s settings on the PC.</div>';
function part(f,d,type){var x=f.formatToParts(d).filter(function(p){return p.type==type})[0];return x?x.value:''}
function draw(){var now=new Date(),here=new Date(now.getFullYear(),now.getMonth(),now.getDate());
 cells.forEach(function(pc){var p=pc[0],c=pc[1];
  try{var f=new Intl.DateTimeFormat(undefined,{timeZone:p.tz,hour:'numeric',minute:'2-digit'}),
   k=new Intl.DateTimeFormat('en-US',{timeZone:p.tz,year:'numeric',month:'numeric',day:'numeric',hour:'numeric',hour12:false});
   var hr=+part(k,now,'hour')%24,there=new Date(+part(k,now,'year'),+part(k,now,'month')-1,+part(k,now,'day')),diff=Math.round((there-here)/864e5);
   c.children[0].textContent=(hr>=6&&hr<18?'☀ ':'🌙 ')+p.name;c.children[1].textContent=f.format(now);
   c.children[2].textContent=diff==0?'Today':diff==1?'Tomorrow':diff==-1?'Yesterday':there.toLocaleDateString()}
  catch(e){c.children[1].textContent='?';c.children[2].textContent='Unknown time zone: '+p.tz}})}
draw();setInterval(draw,15000);
</script></body></html>"""


def phone_page(ctx):
    return PAGE_HTML.replace("__PLACES__", json.dumps(_places(ctx)).replace("<", "\\u003c"))


def phone_call(name, data, ctx):
    return None
