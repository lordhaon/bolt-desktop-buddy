"""Run by the Explorer right-click entry "Send with Bolt": hands the clicked file(s) to the running bot.
Explorer may start this once per selected file; the bot gathers the ones that arrive together."""
import ctypes
import json
import os
import sys
import urllib.request

from paths import DATA_DIR

HERE = str(DATA_DIR)


def main(args=None):
    paths = [os.path.abspath(p) for p in (sys.argv[1:] if args is None else args) if p]
    if not paths:
        return
    try:
        with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
            port = int(json.load(f).get("alert_port", 5005))
    except Exception:
        port = 5005
    req = urllib.request.Request(f"http://127.0.0.1:{port}/send-files", data=json.dumps({"paths": paths}).encode(),
                                 headers={"Content-Type": "application/json", "X-Bolt-Local": "1"})
    try:
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5).read()
    except Exception:
        ctypes.windll.user32.MessageBoxW(0, "Your bot isn't running right now. Start him, then try again.",
                                         "Send with Bolt", 0x40)


if __name__ == "__main__":
    main()
