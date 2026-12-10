"""Notes (notes.py) and how they're shared (sync_core.py). Run: python tests/notes_unit.py"""
import json, sys, tempfile, threading
from pathlib import Path
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))       # the repo
import notes as N, sync_core as S
tmp = Path(tempfile.mkdtemp())
# moving the old notes over from lists.json
(tmp / "lists.json").write_text(json.dumps({"lists": {"shopping": ["milk"]}, "notes": [{"t": 1700000000, "text": "call the plumber"}]}))
N.setup(tmp / "notes.json", tmp / "lists.json")
old = json.loads((tmp / "lists.json").read_text())
assert "notes" not in old and old["lists"] == {"shopping": ["milk"]}, old
ns = N.everything(); assert len(ns) == 1 and ns[0]["text"] == "call the plumber" and ns[0]["c"] == 1700000000000, ns
calls = []
N.on_change = lambda: calls.append(1)
a = N.add("Photosynthesis\n• plants make sugar\n• from light"); assert calls == [1]
assert N.title(a) == "Photosynthesis" and N.find("plumber")[0]["text"] == "call the plumber" and not N.find("zebra")
N.update(a["id"], "Photosynthesis\n• edited"); assert N.everything()[0]["text"].endswith("edited")
# threads don't trample each other
ts = [threading.Thread(target=lambda i=i: N.add(f"n{i}")) for i in range(20)]
[t.start() for t in ts]; [t.join() for t in ts]
assert len(N.everything()) == 22, len(N.everything())

# sync: PC and phone
pc, ph = S.empty(), S.empty()
S.stamp_notes(pc, N.everything(), 1000)
assert len(S.to_notes(pc)) == 22
ph, _ = S.merge(ph, S.clean(json.loads(json.dumps(pc))), 2000, theirs_win=True)
assert len(S.to_notes(ph)) == 22
# phone edits one, PC deletes another, both sync
pn = S.to_notes(ph); target, doomed = pn[0], pn[1]
target["text"], target["u"] = "edited on phone", target["u"] + 5
S.stamp_notes(ph, pn, 3000)
mine = [n for n in N.everything() if n["id"] != doomed["id"]]
S.stamp_notes(pc, mine, 3000)
pc, _ = S.merge(pc, S.clean(ph), 4000)
got = {n["id"]: n["text"] for n in S.to_notes(pc)}
assert doomed["id"] not in got and got[target["id"]] == "edited on phone", got
# the deletion wins even if the other side edits it later
ph2 = json.loads(json.dumps(ph)); ph2["note"][doomed["id"]] = {"t": "late edit", "c": 1, "u": 99999}
pc, _ = S.merge(pc, S.clean(ph2), 5000)
assert "x" in pc["note"][doomed["id"]]
# an older phone that doesn't know notes changes nothing
before = json.dumps(pc["note"], sort_keys=True)
pc, _ = S.merge(pc, S.clean({"rem": {}, "prof": {}}), 6000)
assert json.dumps(pc["note"], sort_keys=True) == before
# a bad notes.json isn't written over
(tmp / "notes.json").write_text("{broken")
assert not N.readable()
try:
    N.add("x"); raise SystemExit("wrote over a broken file")
except OSError:
    pass
assert (tmp / "notes.json").read_text() == "{broken"
print("NOTES UNIT OK")
