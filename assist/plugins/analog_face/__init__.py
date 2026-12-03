"""Analog clock: a clock face for Bolt Assist. Tap the clock on the display to switch to it.

A face is a page with PHONE_KIND = "face": the display draws it over the top of Bolt's stage, with a see-through
background, in place of the built-in clock. It's only looked at: taps go to the display (next face, long-press to dim).
"""
import re

NAME = "Analog clock"
PAGE = "Analog clock"
ICON = "🕰"
DESCRIPTION = "A round clock face with a sweeping second hand, for the Bolt Assist display."
EXAMPLES = []
VERSION = "1.0.0"
AUTHOR = "Bolt"
NEEDS = "2.5.0"
PHONE_KIND = "face"
PHONE_OFFLINE = True
PATTERN = re.compile(r"(?!)")

SETTINGS = [
    {"key": "seconds", "type": "check", "label": "Show the second hand", "default": True},
    {"key": "numbers", "type": "check", "label": "Numbers round the edge", "default": True},
]


def run(text, match, ctx):
    return None


def _opt(ctx, key):
    v = ctx.settings.get(key)
    return next(s["default"] for s in SETTINGS if s.get("key") == key) if v is None else bool(v)


PAGE_HTML = """<!doctype html><html><head><style>
html,body{margin:0;height:100%;overflow:hidden}
body{display:flex;flex-direction:column;align-items:center;justify-content:center}
svg{height:calc(100% - 34px);max-width:100%}
#d{color:var(--muted);font:18px sans-serif;height:28px;margin-top:4px}
.tick{stroke:var(--muted);stroke-linecap:round}.big{stroke:var(--text);stroke-width:3}
.num{fill:var(--text);font:bold 15px sans-serif;text-anchor:middle;dominant-baseline:central}
.h,.m{stroke:var(--text);stroke-linecap:round}.s{stroke:var(--accent);stroke-linecap:round}
</style></head><body>
<svg viewBox="0 0 200 200"><circle cx="100" cy="100" r="96" fill="var(--deep)" fill-opacity=".55" stroke="var(--line)" stroke-width="3"/>
<g id="t"></g><line id="h" class="h" x1="100" y1="100" x2="100" y2="52" stroke-width="7"/>
<line id="m" class="m" x1="100" y1="100" x2="100" y2="28" stroke-width="4.5"/>
<line id="s" class="s" x1="100" y1="114" x2="100" y2="22" stroke-width="2"/>
<circle cx="100" cy="100" r="5" fill="var(--accent)"/></svg><div id="d"></div>
<script>
var SECONDS=__SECONDS__,NUMBERS=__NUMBERS__,t=document.getElementById('t'),ns='http://www.w3.org/2000/svg';
for(var i=0;i<60;i++){var a=i*Math.PI/30,big=i%5==0,l=document.createElementNS(ns,'line'),r1=big?80:85;
 l.setAttribute('x1',100+Math.sin(a)*r1);l.setAttribute('y1',100-Math.cos(a)*r1);l.setAttribute('x2',100+Math.sin(a)*90);l.setAttribute('y2',100-Math.cos(a)*90);
 l.setAttribute('class','tick'+(big?' big':''));l.setAttribute('stroke-width',big?3:1.2);t.appendChild(l);
 if(big&&NUMBERS){var n=document.createElementNS(ns,'text'),h=i/5||12;n.setAttribute('x',100+Math.sin(a)*68);n.setAttribute('y',100-Math.cos(a)*68);n.setAttribute('class','num');n.textContent=h;t.appendChild(n)}}
if(!SECONDS)document.getElementById('s').style.display='none';
function turn(id,deg){document.getElementById(id).setAttribute('transform','rotate('+deg+' 100 100)')}
function tick(){var d=new Date(),ms=d.getMilliseconds(),s=d.getSeconds()+ms/1000,m=d.getMinutes()+s/60,h=d.getHours()%12+m/60;
 turn('h',h*30);turn('m',m*6);turn('s',s*6);
 document.getElementById('d').textContent=d.toLocaleDateString(undefined,{weekday:'long',month:'long',day:'numeric'});
 requestAnimationFrame(tick)}
tick();
</script></body></html>"""


def phone_page(ctx):
    return (PAGE_HTML.replace("__SECONDS__", "true" if _opt(ctx, "seconds") else "false")
            .replace("__NUMBERS__", "true" if _opt(ctx, "numbers") else "false"))


def phone_call(name, data, ctx):
    return None
