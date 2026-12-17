"""Safety: what Bolt keeps from the AI, and a record of what he's done.

- redact(text): card numbers, one-time codes, passwords, API keys and tokens, ID numbers and private keys are swapped for
  "[… hidden]" before anything goes to an AI on the internet (bot.stream_chat). An AI on this PC or your home network
  (Ollama, LM Studio) sees what you typed. "safety_redact" in config; on by default.
- RISKY: words that make an action one he asks "yes?" about first (pilot.py, sending email, Telegram).
- log_action(...): every action (a skill, a routine, an email sent, a pilot click, a Telegram message) goes into
  actions.jsonl in Bolt's data folder, newest last, the last 2000 kept. Menu → Settings → Safety → What he's done.
"""
import ipaddress
import json
import re
import threading
import time
from urllib.parse import urlparse

from paths import DATA_DIR

LOG_PATH = DATA_DIR / "actions.jsonl"
KEEP = 2000
_lock = threading.Lock()


# ------------------------------------------------------------------ hiding secrets
def _luhn(digits):
    total, alt = 0, False
    for d in reversed(digits):
        n = int(d)
        if alt:
            n = n * 2 - 9 if n > 4 else n * 2
        total, alt = total + n, not alt
    return total % 10 == 0


def _card(m):
    digits = re.sub(r"\D", "", m.group(0))
    return "[card number hidden]" if 13 <= len(digits) <= 19 and _luhn(digits) else m.group(0)


_KEYS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)", re.S), "[private key hidden]"),
    (re.compile(r"\bsk-(?:ant-|proj-|or-)?[A-Za-z0-9_\-]{16,}"), "[API key hidden]"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}"), "[token hidden]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[API key hidden]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), "[API key hidden]"),
    (re.compile(r"\bnvapi-[A-Za-z0-9_\-]{20,}"), "[API key hidden]"),
    (re.compile(r"\bxox[abposr]-[A-Za-z0-9\-]{10,}"), "[token hidden]"),
    (re.compile(r"\b\d{8,10}:[A-Za-z0-9_\-]{35,}"), "[token hidden]"),                      # Telegram bot token
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"), "[token hidden]"),   # JWT
    (re.compile(r"\b(?:Bearer)\s+[A-Za-z0-9._\-]{20,}", re.I), "Bearer [token hidden]"),
]
_PASSWORD = re.compile(r"\b((?:pass(?:word|code|phrase)?|pwd|pin(?:\s+number)?|app\s+password)\b(?:\s+(?:is|was|=|:)|\s*[:=]))"
                       r"\s*[\"']?([^\s\"']{3,})", re.I)
_OTP_BEFORE = re.compile(r"\b((?:one[-\s]?time|verification|security|login|sign[-\s]?in|confirmation|auth(?:entication)?|access|"
                         r"2fa|mfa|otp)\s*(?:code|pin|number|passcode)?\s*(?:is|was|:|=)?\s*)(\d[\d\s-]{2,8}\d)\b", re.I)
_OTP_AFTER = re.compile(r"\b(\d{4,8})(\s+is\s+your\s+(?:[\w-]+\s+){0,3}(?:code|pin|otp|passcode))", re.I)
_CODE_WORD = re.compile(r"\b((?:my\s+|the\s+)?code\s+(?:is|was|:)\s*)(\d{4,8})\b", re.I)
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,4})?\b")
_CARDISH = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")
_CVV = re.compile(r"\b((?:cvv|cvc|security\s+code)\s*(?:is|:|=)?\s*)(\d{3,4})\b", re.I)


def redact(text):
    """(text with secrets hidden, how many were hidden)."""
    if not text:
        return text, 0
    n = 0

    def count(pattern, repl, s):
        nonlocal n
        out, k = pattern.subn(repl, s)
        n += k
        return out

    t = text
    for pattern, repl in _KEYS:
        t = count(pattern, repl, t)
    before = t
    t = _CARDISH.sub(_card, t)
    n += t.count("[card number hidden]") - before.count("[card number hidden]")
    t = count(_CVV, lambda m: m.group(1) + "[hidden]", t)
    t = count(_PASSWORD, lambda m: m.group(1) + " [password hidden]", t)
    t = count(_OTP_BEFORE, lambda m: m.group(1) + "[code hidden]", t)
    t = count(_OTP_AFTER, lambda m: "[code hidden]" + m.group(2), t)
    t = count(_CODE_WORD, lambda m: m.group(1) + "[code hidden]", t)
    t = count(_SSN, "[ID number hidden]", t)
    t = count(_IBAN, "[bank account hidden]", t)
    return t, n


def is_local_url(url):
    """An AI on this PC or your home network (so it may see everything)."""
    try:
        host = urlparse(url).hostname or ""
    except ValueError:
        return False
    if host in ("localhost",) or host.endswith((".local", ".lan", ".home.arpa")):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_loopback or ip.is_private or ip.is_link_local
    except ValueError:
        return False


def ai_is_cloud(cfg):
    p = cfg.get("provider")
    if p == "ollama":
        return not is_local_url(cfg.get("ollama_url") or "http://localhost:11434")
    if p == "openai":
        return not is_local_url(cfg.get("openai_url") or "https://api.openai.com/v1")
    return p == "anthropic"


def redact_messages(cfg, messages):
    """The messages, with secrets hidden if they're going to an AI on the internet (and that's on). (messages, hidden)."""
    if not cfg.get("safety_redact", True) or not ai_is_cloud(cfg):
        return messages, 0
    out, total = [], 0
    for m in messages:
        c = m.get("content")
        if isinstance(c, str):
            c, k = redact(c)
            total += k
            m = dict(m, content=c)
        out.append(m)
    return out, total


# ------------------------------------------------------------------ risky actions
RISKY = re.compile(r"\b(?:send|submit|post|publish|tweet|reply\s+all|delete|remove|erase|wipe|format|uninstall|pay|buy|purchase|"
                   r"order|checkout|check\s+out|transfer|withdraw|place\s+order|confirm|accept|agree|sign|shut\s*down|"
                   r"restart|reboot|log\s*off|sign\s*out|empty\s+(?:the\s+)?(?:recycle\s+bin|trash)|discard|overwrite|"
                   r"replace\s+all|install|unsubscribe|block|report)\b", re.I)


def risky(*texts):
    """The first risky word in these (a button's name, what was asked), or ""."""
    for t in texts:
        m = RISKY.search(t or "")
        if m:
            return m.group(0).lower()
    return ""


# ------------------------------------------------------------------ what he's done
def log_action(kind, what, source="", **more):
    """One line in actions.jsonl. Secrets in it are hidden first. Never raises."""
    try:
        rec = {"at": round(time.time(), 1), "kind": str(kind)[:40], "what": redact(str(what))[0][:400],
               "source": str(source)[:40]}
        for k, v in more.items():
            rec[k] = redact(str(v))[0][:400] if isinstance(v, str) else v
        line = json.dumps(rec, ensure_ascii=False)
        with _lock:
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line + "\n")
            if LOG_PATH.stat().st_size > KEEP * 400:
                lines = LOG_PATH.read_text(encoding="utf-8").splitlines()[-KEEP:]
                tmp = LOG_PATH.with_suffix(".tmp")
                tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
                tmp.replace(LOG_PATH)
    except Exception as e:
        print("action log:", e)


def recent(n=200):
    """The last n actions, newest first."""
    try:
        lines = LOG_PATH.read_text(encoding="utf-8").splitlines()[-n:]
    except OSError:
        return []
    out = []
    for line in reversed(lines):
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def clear_log():
    with _lock:
        try:
            LOG_PATH.unlink()
        except OSError:
            pass
