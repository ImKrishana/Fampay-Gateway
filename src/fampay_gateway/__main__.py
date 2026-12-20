from __future__ import annotations

import os
import sys
from datetime import date, timedelta

from .mail import GmailInbox
from .parser import parse_payment, plain_text

USAGE = "usage: GMAIL=you@gmail.com GMAIL_APP_PASSWORD=xxxx python -m fampay_gateway inspect [count] [--raw]"


def main(argv: list) -> int:
    raw = "--raw" in argv
    argv = [a for a in argv if a != "--raw"]
    if len(argv) < 2 or argv[1] != "inspect":
        print(USAGE, file=sys.stderr)
        return 2
    try:
        count = int(argv[2]) if len(argv) > 2 else 10
    except ValueError:
        print(USAGE, file=sys.stderr)
        return 2
    gmail = os.environ.get("GMAIL", "")
    password = os.environ.get("GMAIL_APP_PASSWORD", "")
    if not gmail or not password:
        print(USAGE, file=sys.stderr)
        return 2
    inbox = GmailInbox(gmail, password)
    for mail in inbox.recent(date.today() - timedelta(days=7), count):
        payment = parse_payment(mail)
        print(f"from={mail.sender} date={mail.date} subject={mail.subject!r}")
        print(f"  auth={mail.auth_results[:140]!r}")
        print(f"  parsed={payment if payment else 'not a credit alert'}")
        if raw:
            print(f"  text={plain_text(mail)[:700]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
