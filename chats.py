"""Chat tabs and what Bolt remembers about you, kept in the shared state (sync_core.py) so your other devices have them too.

Chat tabs: the pop-up chat has a tab per conversation. "Chat" and "Watch" (your watch's chats, from the phone) are always
there; + makes more. Each tab is its own conversation for the AI. What you and he say is saved (the newest 80 per tab).

Memories: things about you he keeps and uses when he chats.
    "remember that my dog is called Max"       you tell him
    "what do you remember about me"            he lists them
    "forget that my dog is called Max"         he forgets it
    He also picks up lasting facts on his own after a few messages (the "learn_on_own" setting, on by default):
    the AI reads the chat and writes down anything worth keeping, like the names of your pets or what you like.
    See and delete them in Menu → Memories.
"""
import json
import re
import threading
import time

import sync_core

LEARN_EVERY = 3            # your messages between tries at learning something
REMEMBER = re.compile(r"^(?:hey\s+\w+[,!]?\s+)?(?:please\s+)?(?:can you\s+)?remember\s+(?:that\s+)?(.{3,})$", re.I)
NOT_A_FACT = re.compile(r"^(?:to\b|this\b|that\b|it\b|what\b|the copied\b|when\b|where\b|me\b)|\bas\s+(?:my|the|a)\b", re.I)
FORGET = re.compile(r"^(?:please\s+)?forget\s+(?:that\s+|about\s+|what i (?:said|told you) about\s+)?(.{2,}?)\W*$", re.I)
RECALL = re.compile(r"^(?:what\s+do\s+you\s+(?:remember|know)(?:\s+about\s+me)?|what\s+have\s+you\s+learned(?:\s+about\s+me)?"
                    r"|show\s+(?:me\s+)?(?:your|my)\s+memories|list\s+(?:your\s+)?memories)\W*$", re.I)
LEARNER = ("You help a desktop pet remember its owner. From the chat below, list NEW lasting facts about the user that are "
           "worth remembering for weeks: their name, people and pets in their life, likes and dislikes, hobbies, work or "
           "school, important dates, where they live. Not passing moods, not what they asked for today, nothing about "
           "the pet itself, nothing already known. Write each as a short third-person fact (\"Has a dog named Max\"). "
           "Reply with only a JSON array of strings, [] if there's nothing new.")


def now_ms():
    return int(time.time() * 1000)


class ChatsMixin:
    def init_chats(self):
        """After init_sharing (the shared state is loaded). Hooks the pop-up chat's tabs up."""
        self.chat.me = self.cfg.get("name", "Bolt")
        self.chat_tab = self.cfg.get("chat_tab") or "main"
        self._learn_count = 0
        self._learning = False
        self.chat.said.connect(self.chat_said)
        self.chat.tab_picked.connect(self.pick_tab)
        self.chat.tab_new.connect(self.new_chat_tab)
        self.chat.tab_menu.connect(self.chat_tab_action)
        self.show_chat_tabs()

    # ------------------------------------------------------------ tabs
    def show_chat_tabs(self):
        tabs = sync_core.tabs(self.sync_state)
        if self.chat_tab not in [k for k, _ in tabs]:
            self.chat_tab = "main"
        self.chat.me = self.cfg.get("name", "Bolt")
        self.chat.set_tabs(tabs, self.chat_tab)
        self.chat.show_messages(sync_core.messages(self.sync_state, self.chat_tab), self.chat.me)

    def chats_changed(self):
        """The shared state changed (another device): show the tabs again if they're different."""
        key = json.dumps(self.sync_state.get("chat"), sort_keys=True)
        if key != getattr(self, "_chat_key", None):
            self._chat_key = key
            self.show_chat_tabs()

    def pick_tab(self, k):
        self.chat_tab = k
        self.cfg["chat_tab"] = k
        self.show_chat_tabs()

    def new_chat_tab(self):
        n = 1 + sum(1 for _, name in sync_core.tabs(self.sync_state) if name.startswith("Chat"))
        k = sync_core.new_tab(self.sync_state, f"Chat {n}", now_ms())
        if k is None:
            return self.chat.note(f"That's {sync_core.MAX_TABS} tabs already. Close one first.")
        self._chats_saved()
        self.pick_tab(k)
        self.chat.input.setFocus()

    def chat_tab_action(self, k, what):
        from PySide6.QtWidgets import QInputDialog
        name = dict(sync_core.tabs(self.sync_state)).get(k, "")
        if what == "rename":
            new, ok = QInputDialog.getText(self.chat, "Rename chat", "Name:", text=name)
            if ok and new.strip():
                sync_core.rename_tab(self.sync_state, k, new, now_ms())
        elif what == "clear":
            sync_core.clear_tab(self.sync_state, k, now_ms())
            self.chat.extra.pop(k, None)
        elif what == "close":
            sync_core.close_tab(self.sync_state, k, now_ms())
            self.chat.extra.pop(k, None)
            if k == self.chat_tab:
                self.chat_tab = "main"
        self._chats_saved()
        self.show_chat_tabs()

    def clear_chat(self):
        """/clear: this tab starts over."""
        sync_core.clear_tab(self.sync_state, self.chat_tab, now_ms())
        self.chat.extra.pop(self.chat_tab, None)
        self._chats_saved()
        self.show_chat_tabs()

    def chat_said(self, who, text):
        """A finished line in the pop-up chat: keep it in the open tab."""
        role = "u" if who == "You" else "a"
        if sync_core.add_msg(self.sync_state, self.chat_tab, role, text, now_ms()):
            self._chats_saved()
        if role == "a":
            self.maybe_learn()

    def _chats_saved(self):
        self._chat_key = json.dumps(self.sync_state.get("chat"), sort_keys=True)
        self._save_sync()
        if self.sharing:
            self.sync_soon()

    @property
    def history(self):
        """The open tab's conversation, for the AI."""
        msgs = sync_core.messages(self.sync_state, getattr(self, "chat_tab", "main"))[-int(self.cfg["max_history"]):]
        return [{"role": "user" if m["r"] == "u" else "assistant", "content": re.sub(r"^🎙️ ", "", m["t"])}
                for m in msgs if not (m["r"] == "u" and m["t"].startswith("/"))]

    # ------------------------------------------------------------ memories
    def memory_prompt(self):
        mems = sync_core.memories(self.sync_state)
        if not mems:
            return ""
        lines = "; ".join(m["t"] for m in mems[-60:])
        return (f" Things you remember about the user (use them naturally when they fit, don't list them): {lines}.")

    def memory_command(self, text):
        """"remember …", "forget …", "what do you remember". Returns the answer, or None if it's none of those."""
        t = text.strip()
        if RECALL.match(t):
            mems = sync_core.memories(self.sync_state)
            if not mems:
                return "I don't remember anything about you yet. Tell me something! (\"remember that my dog is called Max\")"
            return "Here's what I remember:\n" + "\n".join(f"• {m['t']}" for m in mems[-25:]) + \
                ("\n…and more in Menu → Memories." if len(mems) > 25 else "")
        m = REMEMBER.match(t)
        if m and not NOT_A_FACT.search(m.group(1)):
            fact = m.group(1).strip(" .!")
            if sync_core.remember(self.sync_state, fact, now_ms(), "you"):
                self.memories_saved()
                return f"🧠 Got it, I'll remember that {fact[0].lower() + fact[1:] if fact[:2] != 'I ' else fact}."
            return "🧠 I already knew that!"
        m = FORGET.match(t)
        if m and not re.match(r"^(?:it|that|this)$", m.group(1).strip(), re.I):
            about = m.group(1)
            if re.match(r"^(?:everything|all of it|all that)", about, re.I):
                return "To forget everything, go to Menu → Memories and press Forget all."
            hits = sync_core.find_memories(self.sync_state, about)
            if not hits:
                return None                  # not one of his memories: maybe a skill's ("forget what you've seen")
            if len(hits) > 3:
                return f"That matches {len(hits)} memories. Say a bit more, or tidy them up in Menu → Memories."
            for h in hits:
                sync_core.forget(self.sync_state, h["id"], now_ms())
            self.memories_saved()
            return "🧠 Forgotten: " + "; ".join(h["t"] for h in hits)
        return None

    def memories_saved(self):
        self._save_sync()
        if self.sharing:
            self.sync_soon()
        page = getattr(self, "_memories_page", None)
        if page is not None:
            page()

    def maybe_learn(self):
        """After every few of your messages, have the AI pick out anything worth remembering (in the background)."""
        if not self.cfg.get("learn_on_own", True) or self._learning:
            return
        msgs = sync_core.messages(self.sync_state, self.chat_tab)
        mine = [m for m in msgs if m["r"] == "u" and not m["t"].startswith("/")]
        if not mine:
            return
        self._learn_count += 1
        if self._learn_count < LEARN_EVERY:
            return
        self._learn_count = 0
        convo = "\n".join(("User: " if m["r"] == "u" else "Pet: ") + m["t"][:400] for m in msgs[-8:])
        known = "\n".join("- " + m["t"] for m in sync_core.memories(self.sync_state)[-60:]) or "(nothing yet)"
        ask = f"Already known:\n{known}\n\nChat:\n{convo}"
        self._learning = True

        def work():
            facts = []
            try:
                got = self.ai_text([{"role": "system", "content": LEARNER}, {"role": "user", "content": ask}], 0.2) or ""
                found = re.search(r"\[.*\]", got, re.S)
                facts = [f for f in json.loads(found.group(0)) if isinstance(f, str)][:5] if found else []
            except Exception as e:
                print("couldn't learn from the chat:", e)
            self.skill_mgr.ui.emit(lambda: self._learned(facts))
        threading.Thread(target=work, daemon=True, name="bolt-learn").start()

    def _learned(self, facts):
        self._learning = False
        new = [f for f in facts if 3 <= len(f.strip()) <= sync_core.MEM_LEN and sync_core.remember(self.sync_state, f, now_ms(), "auto")]
        if new:
            self.memories_saved()
            print("learned:", new)
