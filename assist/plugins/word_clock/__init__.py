"""Word clock: a clock face for Bolt Assist that tells the time in words ("it is twenty past seven"), to the
nearest five minutes. The words that say the time light up; the rest stay dim. Tap the clock on the display to switch to it.
"""
import re

NAME = "Word clock"
PAGE = "Word clock"
ICON = "🔤"
DESCRIPTION = "Tells the time in lit-up words, for the Bolt Assist display."
EXAMPLES = []
VERSION = "1.0.0"
AUTHOR = "Bolt"
NEEDS = "2.5.0"
PHONE_KIND = "face"
PHONE_OFFLINE = True
PATTERN = re.compile(r"(?!)")


def run(text, match, ctx):
    return None


PAGE_HTML = """<!doctype html><html><head><style>
html,body{margin:0;height:100%;overflow:hidden}
body{display:flex;align-items:center;justify-content:center;padding:0 6%;box-sizing:border-box}
#w{font:bold 6.2vmin/1.35 sans-serif;letter-spacing:.06em;text-align:center;text-transform:uppercase}
#w span{color:var(--text);opacity:.13;transition:opacity .8s,color .8s;margin:0 .18em;display:inline-block}
#w span.on{opacity:1;color:var(--accent);text-shadow:0 0 .4em var(--accent)}
#w span.on.hr{color:var(--text);text-shadow:0 0 .4em var(--text)}
</style></head><body><div id="w"></div>
<script>
var WORDS=['it','is','five:m','ten:m','quarter','twenty','half','past','to','one','two','three','four','five','six','seven',
 'eight','nine','ten','eleven','twelve',"o'clock",'in the','morning','afternoon','evening','at night'];
var w=document.getElementById('w'),el={};
WORDS.forEach(function(k){var s=document.createElement('span');s.textContent=k.split(':')[0];w.appendChild(s);el[k]=s});
var HOURS=['twelve','one','two','three','four','five','six','seven','eight','nine','ten','eleven'];
function show(){var d=new Date(),m=Math.round((d.getMinutes()+d.getSeconds()/60)/5)*5,h=d.getHours(),on=['it','is'];
 if(m==60){m=0;h++}
 var hh=h%12;
 if(m==0)on.push("o'clock");
 else if(m<=30){on.push({5:'five:m',10:'ten:m',15:'quarter',20:'twenty',25:'twenty',30:'half'}[m]);if(m==25)on.push('five:m');on.push('past')}
 else{hh=(h+1)%12;var r=60-m;on.push({5:'five:m',10:'ten:m',15:'quarter',20:'twenty',25:'twenty'}[r]);if(r==25)on.push('five:m');on.push('to')}
 var H=(m>30?h+1:h)%24;
 on.push(HOURS[hh]);
 if(H>=5&&H<12)on.push('in the','morning');else if(H>=12&&H<17)on.push('in the','afternoon');else if(H>=17&&H<21)on.push('in the','evening');else on.push('at night');
 WORDS.forEach(function(k){el[k].className=on.indexOf(k)>=0?('on'+(HOURS.indexOf(k)>=0?' hr':'')):''})}
show();setInterval(show,5000);
</script></body></html>"""


def phone_page(ctx):
    return PAGE_HTML


def phone_call(name, data, ctx):
    return None
