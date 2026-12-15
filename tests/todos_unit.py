"""To-dos in the shared state (sync_core.py): sizes, XP paid once, merging, tidying. Run: python tests/todos_unit.py"""
import json, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import sync_core as S
import todos as T

bad = []


def check(what, ok):
    print(("ok   " if ok else "FAIL ") + what)
    ok or bad.append(what)


def rt(s):
    return S.clean(json.loads(json.dumps(s)))


a = S.empty()
k = S.add_todo(a, "  Edit   the video. ", 1000, "big")
check("added, tidied", S.todos(a) == [{"id": k, "t": "Edit the video", "z": "big", "d": 0, "p": 0}])
check("no doubles", S.add_todo(a, "edit the VIDEO", 1001) is None)
check("odd sizes are normal", a["todo"][S.add_todo(a, "x y", 1002, "gigantic")]["z"] == "normal")
check("too soon pays nothing", S.tick_todo(rt(a), k, 1000 + S.TODO_MIN_AGE - 1) == 0)
b = rt(a)
check("a waited one pays its size", S.tick_todo(b, k, 1000 + S.TODO_MIN_AGE) == 35)
check("ticking twice pays nothing", S.tick_todo(b, k, 999_999) == 0)
S.untick_todo(b, k, 1_000_000)
check("unticked, still paid", b["todo"][k]["d"] == 0 and b["todo"][k]["p"] == 1)
check("and pays nothing again", S.tick_todo(b, k, 1_000_001) == 0)

# merging: the paid mark survives an older copy winning on time
c = rt(a)
S.size_todo(c, k, "huge", 5_000_000)                # a later change on a device that never paid
m, _ = S.merge(b, rt(c), 6_000_000)
check("latest change wins", m["todo"][k]["z"] == "huge")
check("paid is kept from either copy", m["todo"][k]["p"] == 1)
check("so it can't pay twice", S.tick_todo(m, k, 7_000_000) == 0)
S.remove_todo(c, k, 8_000_000)
m2, _ = S.merge(m, rt(c), 8_000_001)
check("removed wins", k not in [t["id"] for t in S.todos(m2)])
m3, _ = S.merge(m2, rt(b), 8_000_002, theirs_win=True)
check("and stays removed", k not in [t["id"] for t in S.todos(m3)])

# the list's order, finding, today's total, tidying
d = S.empty()
k1, k2, k3 = (S.add_todo(d, t, n) for t, n in (("water the plants", 1), ("call the plumber", 2), ("buy a new phone case", 3)))
S.tick_todo(d, k1, S.TODO_MIN_AGE + 10)
S.tick_todo(d, k3, S.TODO_MIN_AGE + 20)
check("open first, then done newest first", [t["id"] for t in S.todos(d)] == [k2, k3, k1])
check("find by words", [t["id"] for t in S.find_todos(d, "the plumber")] == [k2])
check("find done ones", [t["id"] for t in S.find_todos(d, "plants", done=True)] == [k1])
check("done since", S.done_since(d, S.TODO_MIN_AGE + 15) == (1, 20) and S.done_since(d, 0) == (2, 40))
S.drop_old_tabs(d, S.TODO_MIN_AGE + 20 + S.DONE_SHOWN + 1)
check("old done ones go", [t["id"] for t in S.todos(d)] == [k2] and "x" in d["todo"][k1])
check("an older device knows none of it", S.merge(d, S.clean({"rem": {}, "prof": {}}), 10**9)[0]["todo"] == d["todo"])
check("junk is dropped", S.clean({"todo": {"abcd1234": {"t": "", "c": 1, "u": 1}, "BAD!": {"t": "x", "c": 1, "u": 1},
                                           "abcd5678": {"t": "ok", "c": 1, "u": 1, "z": "big", "p": 7}}})["todo"]
      == {"abcd5678": {"t": "ok", "z": "big", "c": 1, "u": 1, "d": 0, "p": 0}})

# what you say
for text, want in [("add a big to-do: edit the video", ("big", "edit the video")), ("add milk to my to-do list", ("", "milk")),
                   ("add the shoot to my todo list as a huge one", ("huge", "the shoot")), ("Add a quick task answer that text", ("quick", "answer that text"))]:
    m = T.ADD_SIZED.match(text) or T.ADD_TO.match(text)
    check(f"add: {text}", m and ((m.group(2) if m.re is T.ADD_TO else m.group(1)) or "").lower() == want[0]
          and (m.group(1) if m.re is T.ADD_TO else m.group(2)) == want[1])
for text in ["what's on my to-do list", "to-do list", "my tasks", "what do I need to do today", "show me my todos"]:
    check(f"show: {text}", bool(T.SHOW.match(text)))
for text, want in [("I did call the plumber", "call the plumber"), ("done with the video", "the video"),
                   ("tick off the plumber", "the plumber"), ("cross the plumber off my to-do list", "the plumber"),
                   ("mark the video as done", "the video"), ("I just finished the essay", "the essay")]:
    m = T.DONE.match(text)
    check(f"done: {text}", m and m.group(1) == want)
check("add to shopping isn't a to-do", not T.ADD_TO.match("add milk to my shopping list"))
print("all good" if not bad else f"{len(bad)} FAILED")
sys.exit(1 if bad else 0)
