"""Keep tokens and passwords in Windows Credential Manager instead of config.json."""
PREFIX = "TaskbarBot:"


def get_secret(name):
    try:
        import win32cred
        cred = win32cred.CredRead(PREFIX + name, win32cred.CRED_TYPE_GENERIC)
        blob = cred["CredentialBlob"]
        return blob.decode("utf-16-le") if isinstance(blob, bytes) else str(blob)
    except Exception:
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
