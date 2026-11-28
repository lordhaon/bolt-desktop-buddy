"""Keep tokens and passwords in Windows Credential Manager instead of config.json."""
PREFIX = "TaskbarBot:"


NOT_FOUND = 1168


class SecretError(Exception):
    """Windows couldn't be asked. That isn't the same as "there is no such secret"."""


def read_secret(name):
    """The secret, or "" if there is none. Raises SecretError if it can't tell."""
    try:
        import win32timezone  # noqa: F401   CredRead needs it, and the packaged app only has what's imported
        import win32cred
        cred = win32cred.CredRead(PREFIX + name, win32cred.CRED_TYPE_GENERIC)
        blob = cred["CredentialBlob"]
        return blob.decode("utf-16-le") if isinstance(blob, bytes) else str(blob)
    except Exception as e:
        if getattr(e, "winerror", None) == NOT_FOUND:
            return ""
        raise SecretError(f"{type(e).__name__}: {e}")


def get_secret(name):
    try:
        return read_secret(name)
    except SecretError as e:
        print(f"couldn't read the secret {name}:", e)
        return ""


def set_secret(name, value):
    import win32cred
    if not value:
        try:
            win32cred.CredDelete(PREFIX + name, win32cred.CRED_TYPE_GENERIC)
        except Exception:
            pass
        return
    win32cred.CredWrite({
        "Type": win32cred.CRED_TYPE_GENERIC,
        "TargetName": PREFIX + name,
        "UserName": name,
        "CredentialBlob": value,
        "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
        "Comment": "Taskbar Bot",
    }, 0)
