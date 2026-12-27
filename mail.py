"""Reads invoice attachments from unread emails in a test inbox."""
import email, imaplib, os, pathlib
from email import policy

TYPES = (".pdf", ".jpg", ".jpeg", ".png", ".docx")

def login():
    box = imaplib.IMAP4_SSL("imap.gmail.com", timeout=20)
    box.login(os.environ["EMAIL_ADDRESS"], os.environ["EMAIL_APP_PASSWORD"].replace(" ", ""))
    box.select("INBOX")
    return box

def fetch(limit=5):
    """Return (files, ids). Each file is (name, bytes, sender). Messages stay unread until mark_read."""
    box = login()
    files, ids = [], []
    try:
        _, found = box.uid("search", None, "UNSEEN")
        for uid in found[0].split()[:limit]:
            _, data = box.uid("fetch", uid, "(BODY.PEEK[])")
            message = email.message_from_bytes(data[0][1], policy=policy.default)
            for part in message.iter_attachments():
                name = pathlib.Path(part.get_filename() or "").name
                content = part.get_payload(decode=True)
                if name.lower().endswith(TYPES) and content and len(content) < 10_000_000:
                    files.append((f"mail{uid.decode()}_{name}", content, str(message["From"])))
            ids.append(uid)
    finally:
        box.logout()
    return files, ids

def mark_read(ids):
    box = login()
    try:
        for uid in ids:
            box.uid("store", uid, "+FLAGS", "(\\Seen)")
    finally:
        box.logout()
