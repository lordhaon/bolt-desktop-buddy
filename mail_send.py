"""Email beyond "you've got mail": read a message, find someone's address, save a draft, send.

Uses the account in Menu → Settings → Connections (IMAP server, address, app password). Reading never marks anything as
read (BODY.PEEK). Drafts go into your Drafts folder, where your phone and Gmail see them too. Sending uses the matching
SMTP server, and Bolt always asks "yes?" first (skills/email.py) and writes it in Settings → Safety → What he's done.
"""
import email
import email.policy
import email.utils
import html
import imaplib
import re
import smtplib
import ssl
import time
from email.message import EmailMessage

from mailcheck import decode, sender_name

SMTP = {   # imap server -> (smtp server, port, ssl from the start)
    "imap.gmail.com": ("smtp.gmail.com", 465, True),
    "outlook.office365.com": ("smtp-mail.outlook.com", 587, False),
    "imap-mail.outlook.com": ("smtp-mail.outlook.com", 587, False),
    "imap.mail.yahoo.com": ("smtp.mail.yahoo.com", 465, True),
    "imap.mail.me.com": ("smtp.mail.me.com", 587, False),
    "imap.aol.com": ("smtp.aol.com", 465, True),
}
ADDRESS = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")


def smtp_for(imap_server):
    s = (imap_server or "").lower()
    if s in SMTP:
        return SMTP[s]
    return ("smtp." + s[5:] if s.startswith("imap.") else s, 465, True)


def account(cfg, get_secret):
    """(server, port, user, password) from the settings, or None if email isn't set up."""
    pw = get_secret("email_password") or ""
    if not (cfg.get("email_enabled") and cfg.get("email_server") and cfg.get("email_user") and pw):
        return None
    return cfg["email_server"], int(cfg.get("email_port", 993)), cfg["email_user"], pw


def _ctx():
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


def _imap(acct):
    server, port, user, pw = acct
    m = imaplib.IMAP4_SSL(server, port, ssl_context=_ctx(), timeout=20)
    m.login(user, pw)
    return m


def _quote(s):
    return '"' + str(s).replace("\\", "").replace('"', "")[:80] + '"'


def text_of(msg, limit=4000):
    """The readable text of an email (plain text, or the HTML with its tags taken out)."""
    part = msg.get_body(preferencelist=("plain", "html")) if hasattr(msg, "get_body") else None
    if part is None:
        return ""
    try:
        body = part.get_content()
    except Exception:
        body = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
    if part.get_content_type() == "text/html":
        body = re.sub(r"(?is)<(script|style).*?</\1>", " ", body)
        body = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", body)
        body = html.unescape(re.sub(r"<[^>]+>", " ", body))
    lines, out = [l.rstrip() for l in body.replace("\r", "").split("\n")], []
    for l in lines:
        if re.match(r"^On .{5,200} wrote:$", l.strip()) or l.startswith(">"):
            break                                          # the old messages quoted under a reply
        out.append(re.sub(r"[ \t]+", " ", l).strip())
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    return text[:limit] + ("…" if len(text) > limit else "")


def latest(acct, frm="", unread_only=False, folder="INBOX"):
    """The newest message (from someone whose name or address contains `frm`): a dict, or None."""
    m = _imap(acct)
    try:
        m.select(f'"{folder}"', readonly=True)
        crit = []
        if unread_only:
            crit.append("UNSEEN")
        if frm:
            crit += ["FROM", _quote(frm)]
        typ, data = m.uid("search", None, *(crit or ["ALL"]))
        uids = data[0].split() if data and data[0] else []
        if not uids:
            return None
        typ, d = m.uid("fetch", uids[-1], "(BODY.PEEK[])")
        raw = next((x[1] for x in d or [] if isinstance(x, tuple)), None)
        if raw is None:
            return None
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        name, addr = email.utils.parseaddr(decode(msg.get("Reply-To") or msg.get("From")))
        return {"from": sender_name(msg.get("From")), "address": addr, "subject": decode(msg.get("Subject")) or "(no subject)",
                "date": msg.get("Date", ""), "id": msg.get("Message-ID", ""), "refs": msg.get("References", ""),
                "text": text_of(msg)}
    finally:
        try:
            m.logout()
        except Exception:
            pass


def find_address(acct, who):
    """Someone's email address from the mail you've had from them (or sent them): (name, address) or None."""
    if ADDRESS.fullmatch(who.strip()):
        return who.strip(), who.strip()
    m = _imap(acct)
    try:
        folders = ["INBOX"] + _special(m, "\\Sent")
        for folder in folders:
            if m.select(f'"{folder}"', readonly=True)[0] != "OK":
                continue
            field = "TO" if folder != "INBOX" else "FROM"
            typ, data = m.uid("search", None, field, _quote(who))
            uids = data[0].split() if data and data[0] else []
            if not uids:
                continue
            typ, d = m.uid("fetch", uids[-1], f"(BODY.PEEK[HEADER.FIELDS ({field})])")
            raw = next((x[1] for x in d or [] if isinstance(x, tuple)), b"")
            msg = email.message_from_bytes(raw)
            for name, addr in email.utils.getaddresses([decode(msg.get(field))]):
                if who.lower() in (name + " " + addr).lower():
                    return name or addr, addr
        return None
    finally:
        try:
            m.logout()
        except Exception:
            pass


def _special(m, flag):
    """Folders with a special-use flag (\\Drafts, \\Sent), e.g. "[Gmail]/Drafts"."""
    out = []
    try:
        typ, data = m.list()
        for line in data or []:
            s = line.decode("utf-8", "replace") if isinstance(line, bytes) else str(line)
            if flag.lower() in s.lower():
                mm = re.search(r'"([^"]+)"\s*$|(\S+)\s*$', s)
                if mm:
                    out.append(mm.group(1) or mm.group(2))
    except Exception:
        pass
    return out


def build(acct, to, subject, body, reply_to=None):
    msg = EmailMessage()
    msg["From"] = acct[2]
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid()
    if reply_to and reply_to.get("id"):
        msg["In-Reply-To"] = reply_to["id"]
        msg["References"] = (reply_to.get("refs", "") + " " + reply_to["id"]).strip()
    msg.set_content(body)
    return msg


def save_draft(acct, msg):
    """Into your Drafts folder. Returns the folder's name."""
    m = _imap(acct)
    try:
        folder = (_special(m, "\\Drafts") or ["Drafts"])[0]
        typ, _ = m.append(f'"{folder}"', "(\\Draft \\Seen)", imaplib.Time2Internaldate(time.time()), msg.as_bytes())
        if typ != "OK":
            raise RuntimeError(f"couldn't save to {folder}")
        return folder
    finally:
        try:
            m.logout()
        except Exception:
            pass


def send(acct, msg):
    server, _, user, pw = acct
    host, port, direct = smtp_for(server)
    if direct:
        with smtplib.SMTP_SSL(host, port, context=_ctx(), timeout=30) as s:
            s.login(user, pw)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.starttls(context=_ctx())
            s.login(user, pw)
            s.send_message(msg)
