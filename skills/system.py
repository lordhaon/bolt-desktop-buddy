"""How your PC is doing: CPU, memory, disks, battery, uptime, network."""
import re
import socket
import time

import psutil

NAME = "PC status"
DESCRIPTION = "CPU, memory, disk space, battery, uptime and IP address."
EXAMPLES = ["how's my pc doing", "cpu usage", "how much ram am I using", "disk space", "what's using my cpu",
            "battery", "uptime", "what's my ip address"]
PATTERN = re.compile(r"\b(?:cpu|processor|ram|memory usage|how much (?:ram|memory)|disk space|drive space|storage|"
                     r"free space|battery|uptime|ip address|(?:my|the) (?:pc|computer)(?: doing| status)?|"
                     r"system (?:status|info|stats)|what'?s (?:using|eating|hogging))\b", re.I)
PRIORITY = 60


def gb(n):
    return f"{n / 1024 ** 3:.0f} GB" if n >= 10 * 1024 ** 3 else f"{n / 1024 ** 3:.1f} GB"


def top_procs(key, n=3):
    procs = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            if key == "cpu":
                procs.append((p.cpu_percent(None), p))
            else:
                procs.append((p.info["memory_info"].rss, p))
        except Exception:
            pass
    if key == "cpu":
        time.sleep(0.6)
        procs = []
        for p in psutil.process_iter(["name"]):
            try:
                procs.append((p.cpu_percent(None) / psutil.cpu_count(), p))
            except Exception:
                pass
    procs.sort(key=lambda x: -x[0])
    out, seen = [], set()
    for v, p in procs:
        name = (p.info.get("name") or "?").replace(".exe", "")
        if name.lower() in seen or name in ("System Idle Process", "Idle"):
            continue
        seen.add(name.lower())
        out.append(f"{name} {v:.0f}%" if key == "cpu" else f"{name} {gb(v)}")
        if len(out) == n:
            break
    return ", ".join(out)


def run(text, match, ctx):
    t = text.lower()
    if re.search(r"using|eating|hogging|top", t):
        if re.search(r"ram|memory", t):
            top = top_procs("mem")
            ctx.bot.top_procs = (top.split(",")[0].rsplit(" ", 2)[0], time.time())
            return "🧠 Biggest memory users: " + top
        psutil.cpu_percent(None)
        top = top_procs("cpu")
        ctx.bot.top_procs = (top.split(",")[0].rsplit(" ", 1)[0], time.time())     # for "close the top one" (close_app.py)
        return "🔥 Busiest right now: " + top
    if "ip" in t.split() or "ip address" in t:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
            s.close()
        except Exception:
            ip = socket.gethostbyname(socket.gethostname())
        return f"🌐 Your local IP is {ip} (on {socket.gethostname()})."
    if "battery" in t:
        b = psutil.sensors_battery()
        if not b:
            return "🔌 No battery here. You're on wall power, like a proper desktop."
        state = "charging" if b.power_plugged else f"about {int(b.secsleft // 3600)}h {int(b.secsleft % 3600 // 60)}m left" \
            if b.secsleft and b.secsleft > 0 else "on battery"
        return f"🔋 Battery {b.percent:.0f}%, {state}."
    if "uptime" in t:
        up = time.time() - psutil.boot_time()
        d, rem = divmod(int(up), 86400)
        h, m = rem // 3600, rem % 3600 // 60
        return f"⏱️ Up for {f'{d} days, ' if d else ''}{h}h {m}m."
    if re.search(r"disk|drive|storage|space", t):
        parts = []
        for p in psutil.disk_partitions(all=False):
            if "cdrom" in p.opts or not p.fstype:
                continue
            try:
                u = psutil.disk_usage(p.mountpoint)
            except Exception:
                continue
            parts.append(f"{p.device.rstrip(chr(92))} {gb(u.free)} free of {gb(u.total)}"
                         + (" ⚠️" if u.percent > 90 else ""))
        return "💾 " + " · ".join(parts)
    cpu = psutil.cpu_percent(0.5)
    mem = psutil.virtual_memory()
    if re.search(r"ram|memory", t):
        return f"🧠 Memory: {gb(mem.used)} of {gb(mem.total)} used ({mem.percent:.0f}%)."
    if re.search(r"cpu|processor", t):
        return f"🔥 CPU at {cpu:.0f}% across {psutil.cpu_count()} threads."
    c = psutil.disk_usage("C:\\")
    mood = "Purring like a kitten." if cpu < 30 and mem.percent < 75 else "Working pretty hard!" if cpu < 80 else "Sweating bullets!"
    return (f"🖥️ CPU {cpu:.0f}% · RAM {mem.percent:.0f}% ({gb(mem.used)}/{gb(mem.total)}) · "
            f"C: {gb(c.free)} free. {mood}")
