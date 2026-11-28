#!/usr/bin/env python3
"""Morning check for homelab backup-failure alerts in the shiny@ mailbox.

Runs on kubebase as root (it reads the SMTP password from /root/.msmtprc,
which is root-only, mode 600). Connects to DreamHost IMAP, looks for
backup-failure alert mail — subject "[homelab] n8n backup FAILED ..." —
and reports only NEW ones (deduped by Message-ID in the state file).

Output contract (for the morning cron worker):
  OK ...    -> no new failure alerts; stay silent.
  ALERT ... -> one or more new failure alerts; report them to Mike.
  ERROR ... -> the check itself failed (IMAP down, login failed, ...);
               report that the CHECK failed, not that a backup failed.
The password is never printed, logged, or included in output.
"""
import imaplib
import re
import socket
import sys
from email import policy
from email.parser import BytesParser

IMAP_HOST = "imap.dreamhost.com"
IMAP_PORT = 993
MSMTP_CONF = "/root/.msmtprc"
STATE_FILE = "/home/cy/.shiny-seen"
SUBJECT_NEEDLE = "n8n backup FAILED"


def read_msmtp_creds(path=MSMTP_CONF):
    user = password = None
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line.startswith("user ") and user is None:
                user = line.split(None, 1)[1].strip()
            elif line.startswith("password ") and password is None:
                password = line.split(None, 1)[1].strip()
    if not user or not password:
        raise RuntimeError("msmtp config has no user/password")
    return user, password


def load_seen():
    try:
        with open(STATE_FILE) as f:
            return {line.strip() for line in f if line.strip()}
    except FileNotFoundError:
        return set()


def save_seen(seen):
    with open(STATE_FILE, "w") as f:
        for mid in sorted(seen):
            f.write(mid + "\n")


def main():
    socket.setdefaulttimeout(30)
    try:
        user, password = read_msmtp_creds()
    except Exception as e:
        print(f"ERROR cannot read msmtp credentials: {e}")
        return 2
    try:
        imap = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
        imap.login(user, password)
        imap.select("INBOX", readonly=True)
        _typ, data = imap.uid("SEARCH", None, f'(SUBJECT "{SUBJECT_NEEDLE}")')
        uids = data[0].split() if data and data[0] else []
        seen = load_seen()
        new_alerts = []
        for uid in uids:
            _typ, msg_data = imap.uid("FETCH", uid, "(RFC822)")
            raw = msg_data[0][1]
            msg = BytesParser(policy=policy.default).parsebytes(raw)
            mid = (msg.get("Message-ID") or "").strip() or f"uid-{uid.decode()}"
            if mid in seen:
                continue
            seen.add(mid)
            body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        body = part.get_content()
                        break
            else:
                body = msg.get_content() if msg.get_content_type() == "text/plain" else ""
            reason = ""
            m = re.search(r"Reason:\s*(.*)", body or "")
            if m:
                reason = m.group(1).strip()
            new_alerts.append(
                f"{msg.get('Date', '?')} | {msg.get('Subject', '?')}"
                + (f" | {reason}" if reason else "")
            )
        imap.logout()
        save_seen(seen)
    except Exception as e:
        print(f"ERROR IMAP check failed: {e}")
        return 2
    if new_alerts:
        print(f"ALERT {len(new_alerts)} new backup-failure email(s) in shiny@ inbox:")
        for a in new_alerts:
            print(f" - {a}")
        return 0
    print(f"OK no new backup-failure alerts ({len(uids)} failure email(s) total in inbox, all seen before)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
