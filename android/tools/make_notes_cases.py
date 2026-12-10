"""Writes app/src/test/resources/notes_cases.json: random notes worked out by the PC's sync_core.py, so the phone's
SyncCore (NotesSyncTest) is checked against the same answers. Run it again after changing how notes merge or stamp:

    python android/tools/make_notes_cases.py
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import sync_core as S  # noqa: E402

NOW = 1_765_000_000_000
rnd = random.Random(270)
IDS = [f"note{i:04d}" for i in range(14)]
WORDS = "plumber wifi kettle Photosynthesis volcano meeting budget\n• one\n• two".split(" ")


def text():
    return " ".join(rnd.choice(WORDS) for _ in range(rnd.randint(1, 5)))


def notes():
    out = {}
    for k in rnd.sample(IDS, rnd.randint(0, 9)):
        if rnd.random() < 0.25:
            out[k] = {"x": NOW - rnd.choice([1000, 5_000_000, 200 * 86_400_000])}       # some too old to keep
        else:
            c = NOW - rnd.randint(10_000, 9_000_000)
            out[k] = {"t": text(), "c": c, "u": c + rnd.choice([0, 0, 500, 9000])}
    return out


cases = []
for _ in range(120):
    a, b, win = notes(), notes(), rnd.random() < 0.5
    for k in set(a) & set(b):               # the same note on both: sometimes edited on one side, sometimes a tie
        if "x" not in a[k] and "x" not in b[k] and rnd.random() < 0.4:
            b[k] = dict(b[k], c=a[k]["c"], u=a[k]["u"])
    sa, sb = S.clean({"note": a}), S.clean({"note": b})
    out, _ = S.merge(sa, sb, NOW, theirs_win=win)
    # this device's notes: some kept, some edited, some gone, some new (ids that were never deleted)
    local = []
    for k, e in sa["note"].items():
        if "x" in e or rnd.random() < 0.2:
            continue
        n = {"id": k, "text": e["t"], "c": e["c"], "u": e["u"]}
        if rnd.random() < 0.3:
            n["text"], n["u"] = text() + " (edited)", e["u"] + rnd.choice([-5000, 0, 7000])
        local.append(n)
    for k in IDS:
        if k not in sa["note"] and rnd.random() < 0.1:
            local.append({"id": k, "text": text(), "c": NOW - 50, "u": NOW - 50})
    stamped = json.loads(json.dumps(sa))
    S.stamp_notes(stamped, [dict(n) for n in local], NOW)
    cases.append({"a": a, "b": b, "win": win, "out": out["note"], "local": local, "stamped": stamped["note"],
                  "list": S.to_notes(out)})

dest = ROOT / "android" / "app" / "src" / "test" / "resources" / "notes_cases.json"
dest.write_text(json.dumps({"now": NOW, "cases": cases}, indent=0), encoding="utf-8")
print(len(cases), "cases ->", dest)
