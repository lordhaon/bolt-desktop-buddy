"""Chat tabs, memories, skill data and the host in the shared state (sync_core.py), and the memory commands (chats.py).
Run: python tests/chats_unit.py"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import chats as C  # noqa: E402
import sync_core as S  # noqa: E402

fails = 0


def check(name, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + name)
    fails += 0 if ok else 1


def rt(s):
    """Through JSON and clean(), as it would come from another device."""
    return S.clean(json.loads(json.dumps(s)))


# ---- tabs
a = S.empty()
check("fixed tabs are always there", [k for k, _ in S.tabs(a)] == ["main", "watch"])
S.add_msg(a, "main", "u", "hi", 1000)
S.add_msg(a, "main", "a", "hello!", 1000)
check("messages keep their order even with the same clock", [m["t"] for m in S.messages(a, "main")] == ["hi", "hello!"])
k = S.new_tab(a, "Homework", 2000)
check("a new tab", (k, "Homework") in S.tabs(a))
b = rt(a)
S.add_msg(b, k, "u", "from the phone", 3000)
S.add_msg(a, k, "u", "from the PC", 3001)
m, _ = S.merge(a, rt(b), 4000)
check("messages from both devices are kept", sorted(x["t"] for x in S.messages(m, k)) == ["from the PC", "from the phone"])
S.rename_tab(b, k, "Maths", 5000)
m, _ = S.merge(m, rt(b), 6000)
check("a rename comes across", dict(S.tabs(m))[k] == "Maths")
c = rt(m)
S.close_tab(c, k, 7000)
S.add_msg(m, k, "u", "late message", 7500)
m2, _ = S.merge(m, rt(c), 8000)
check("a closed tab stays closed", k not in dict(S.tabs(m2)))
m3, _ = S.merge(rt(c), m, 8000)
check("...whichever way round", k not in dict(S.tabs(m3)))
S.close_tab(m2, "main", 9000)
check("closing Chat only clears it", "main" in dict(S.tabs(m2)) and S.messages(m2, "main") == [])
m4, _ = S.merge(m2, rt(a), 9500)
check("cleared messages don't come back from another device", S.messages(m4, "main") == [])
S.add_msg(m4, "main", "u", "fresh start", 9600)
check("new messages after clearing are kept", [x["t"] for x in S.messages(rt(m4), "main")] == ["fresh start"])
big = S.empty()
for i in range(S.MSGS_PER_TAB + 25):
    S.add_msg(big, "main", "u", f"m{i}", 10_000 + i)
check("only the newest messages are kept", len(S.messages(big, "main")) == S.MSGS_PER_TAB
      and S.messages(big, "main")[-1]["t"] == f"m{S.MSGS_PER_TAB + 24}")
for i in range(S.MAX_TABS + 3):
    S.new_tab(big, "x", 20_000 + i)
check("there's a limit on tabs", len(S.tabs(big)) == S.MAX_TABS)
bad = {"chat": {"main": {"x": 5}, "zzzz": {"n": "ok", "u": 1, "c": 1, "k": 0, "m": {"abcd": {"r": "q", "t": "x", "at": 3}}}}}
cl = S.clean(bad)
check("a fixed tab can't be closed by another device", "main" not in cl["chat"])
check("bad messages are dropped", cl["chat"]["zzzz"]["m"] == {})

# ---- memories
a = S.empty()
check("remember", S.remember(a, "my dog is called Max", 1000) is not None)
check("not twice", S.remember(a, "My dog is called Max.", 1001) is None)
check("a different fact is kept too", S.remember(a, "my dog is called Rex", 1002) is not None and len(S.memories(a)) == 2)
S.forget(a, S.find_memories(a, "max")[0]["id"], 1002)
S.remember(a, "Likes pizza", 1003, "auto")
b = rt(a)
check("memories travel", [m["s"] for m in S.memories(b)] == ["you", "auto"])
S.forget(b, S.find_memories(b, "pizza")[0]["id"], 2000)
m, _ = S.merge(a, rt(b), 3000)
check("forgetting travels too", [x["t"] for x in S.memories(m)] == ["my dog is called Rex"])

# ---- skill data and the host
a = S.empty()
S.stamp_kv(a, "lists", {"shopping": ["milk"]}, 1000)
S.stamp_kv(a, "scripts", {"evil": "rm"}, 1000)
check("only data skills are shared", list(a["kv"]) == ["lists"])
b = rt(a)
S.stamp_kv(b, "lists", {"shopping": ["milk", "eggs"]}, 2000)
m, _ = S.merge(a, rt(b), 3000)
check("the newer list wins", S.kv(m, "lists") == {"shopping": ["milk", "eggs"]})
check("no host picked: the default", S.host(a, "pc1") == "pc1")
S.set_host(b, "phone_123", 4000)
m, _ = S.merge(m, rt(b), 5000)
check("the host travels", S.host(m, "pc1") == "phone_123")
old = {"rem": {}, "prof": {}, "note": {}, "pet": S.empty()["pet"]}      # an older device knows none of it
m2, _ = S.merge(m, S.clean(old), 6000)
check("an older device's copy changes nothing", S.host(m2) == "phone_123" and S.kv(m2, "lists") == S.kv(m, "lists"))


# ---- what you say to him (chats.py)
class FakeBot(C.ChatsMixin):
    def __init__(self):
        self.sync_state = S.empty()
        self.cfg = {"max_history": 20}
        self.sharing = False

    def _save_sync(self):
        pass


bot = FakeBot()
say = bot.memory_command
check("\"remember that…\" keeps it", "remember" in (say("remember that my sister's birthday is May 3") or "")
      and S.memories(bot.sync_state)[0]["t"] == "my sister's birthday is May 3")
check("not \"remember to…\" (that's a reminder)", say("remember to call mom") is None)
check("not \"remember what I copied as…\" (Open my stuff)", say("remember what I copied as my game folder") is None)
check("\"what do you remember\"", "sister" in (say("what do you remember about me?") or ""))
check("\"forget…\"", "Forgotten" in (say("forget my sister's birthday") or "") and S.memories(bot.sync_state) == [])
check("\"forget it\" isn't a memory command", say("forget it") is None)
S.add_msg(bot.sync_state, "main", "u", "/help", 1)
S.add_msg(bot.sync_state, "main", "u", "🎙️ hi there", 2)
S.add_msg(bot.sync_state, "main", "a", "hey!", 3)
check("the AI gets the open tab, without commands", bot.history == [{"role": "user", "content": "hi there"},
                                                                     {"role": "assistant", "content": "hey!"}])

print("all good" if not fails else f"{fails} failed")
sys.exit(1 if fails else 0)
