"""Math and unit conversions, done safely (no eval)."""
import ast
import math
import operator
import re

NAME = "Calculator & conversions"
DESCRIPTION = "Quick math, percentages and unit conversions."
EXAMPLES = ["what's 15% of 80", "12 times 7", "square root of 144", "convert 5 miles to km", "72 f to c",
            "3 cups in ml"]
PATTERN = re.compile(r"\d|\bsquare root\b", re.I)
PRIORITY = 70

WORDS = [(r"\bplus\b", "+"), (r"\bminus\b", "-"), (r"\b(?:times|multiplied by|x)\b", "*"), (r"×", "*"),
         (r"\bdivided by\b|÷", "/"), (r"\bto the power of\b|\^", "**"), (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3"),
         (r"\bmod(?:ulo)?\b", "%")]
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Pow: operator.pow, ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos}

# unit -> (kind, factor to base unit)   base: m, kg, l, m/s
UNITS = {}
for names, kind, f in [
    (("mm", "millimeter", "millimeters", "millimetre", "millimetres"), "len", 0.001),
    (("cm", "centimeter", "centimeters", "centimetre", "centimetres"), "len", 0.01),
    (("m", "meter", "meters", "metre", "metres"), "len", 1), (("km", "kilometer", "kilometers", "kilometre", "kilometres", "k"), "len", 1000),
    (("in", "inch", "inches", '"'), "len", 0.0254), (("ft", "foot", "feet", "'"), "len", 0.3048),
    (("yd", "yard", "yards"), "len", 0.9144), (("mi", "mile", "miles"), "len", 1609.344),
    (("g", "gram", "grams"), "mass", 0.001), (("kg", "kilo", "kilos", "kilogram", "kilograms"), "mass", 1),
    (("oz", "ounce", "ounces"), "mass", 0.0283495), (("lb", "lbs", "pound", "pounds"), "mass", 0.453592),
    (("st", "stone", "stones"), "mass", 6.35029),
    (("ml", "milliliter", "milliliters", "millilitre", "millilitres"), "vol", 0.001),
    (("l", "liter", "liters", "litre", "litres"), "vol", 1), (("cup", "cups"), "vol", 0.236588),
    (("tsp", "teaspoon", "teaspoons"), "vol", 0.00492892), (("tbsp", "tablespoon", "tablespoons"), "vol", 0.0147868),
    (("floz", "fl oz", "fluid ounce", "fluid ounces"), "vol", 0.0295735), (("pt", "pint", "pints"), "vol", 0.473176),
    (("qt", "quart", "quarts"), "vol", 0.946353), (("gal", "gallon", "gallons"), "vol", 3.78541),
    (("mph",), "spd", 0.44704), (("kph", "kmh", "km/h"), "spd", 0.277778), (("m/s",), "spd", 1),
]:
    for n in names:
        UNITS[n] = (kind, f)
TEMPS = {"c": "C", "celsius": "C", "centigrade": "C", "f": "F", "fahrenheit": "F", "k": "K", "kelvin": "K",
         "degrees c": "C", "degrees f": "F", "°c": "C", "°f": "F"}
UNIT_ALT = "|".join(sorted((re.escape(u) for u in list(UNITS) + list(TEMPS)), key=len, reverse=True))
CONV = re.compile(rf"^(?:convert\s+)?(-?\d+(?:\.\d+)?)\s*(?:degrees\s+)?({UNIT_ALT})\s+(?:to|in|into|as)\s+(?:degrees\s+)?({UNIT_ALT})$", re.I)


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(b) > 100:
            raise ValueError("too big")
        return OPS[type(node.op)](a, b)
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "sqrt" and len(node.args) == 1:
        return math.sqrt(_eval(node.args[0]))
    raise ValueError("not math")


def nice(x):
    if isinstance(x, float) and x.is_integer() and abs(x) < 1e15:
        return f"{int(x):,}"
    return f"{x:,.4f}".rstrip("0").rstrip(".") if isinstance(x, float) else f"{x:,}"


def run(text, match, ctx):
    from skills import clean
    t = clean(text).lower().strip(" ?!.")
    t = re.sub(r"^(?:what(?:'s| is)|calculate|compute|work out|how much is|convert)\s+", "", t).strip()
    t = t.replace(",", "")

    m = CONV.match(t)
    if m:
        v, a, b = float(m.group(1)), m.group(2).lower(), m.group(3).lower()
        if a in TEMPS and b in TEMPS:
            a, b = TEMPS[a], TEMPS[b]
            c = {"C": v, "F": (v - 32) * 5 / 9, "K": v - 273.15}[a]
            out = {"C": c, "F": c * 9 / 5 + 32, "K": c + 273.15}[b]
            return f"{nice(v)}°{a} is {nice(round(out, 1))}°{b}."
        if a in UNITS and b in UNITS and UNITS[a][0] == UNITS[b][0]:
            out = v * UNITS[a][1] / UNITS[b][1]
            return f"{nice(v)} {a} is {nice(round(out, 3))} {b}."
        return None

    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(?:%|percent)\s+of\s+(-?\d+(?:\.\d+)?)", t)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return f"{nice(a)}% of {nice(b)} is {nice(round(a * b / 100, 4))}."
    m = re.fullmatch(r"(?:the\s+)?square root of\s+(\d+(?:\.\d+)?)", t)
    if m:
        return f"The square root of {m.group(1)} is {nice(round(math.sqrt(float(m.group(1))), 6))}."

    expr = t
    for pat, rep in WORDS:
        expr = re.sub(pat, rep, expr)
    if not re.fullmatch(r"[\d\s.+\-*/%()]+", expr) or not re.search(r"\d\s*[-+*/%]", expr):
        return None                    # not a sum: let the AI have it
    try:
        val = _eval(ast.parse(expr.replace("%", " % "), mode="eval"))
    except ZeroDivisionError:
        return "Dividing by zero? Nice try. My circuits aren't falling for that."
    except Exception:
        return None
    if isinstance(val, float):
        val = round(val, 6)
    return f"{t} = {nice(val)}"
