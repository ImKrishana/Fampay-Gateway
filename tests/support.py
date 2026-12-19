from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional

from fampay_gateway import FamPayGateway, RawMail
from fampay_gateway.parser import IST

NOW = datetime(2026, 12, 19, 10, 20, tzinfo=IST)
FRESH = datetime(2026, 12, 19, 10, 15, tzinfo=IST)
UTR = "123456789012"
_UNSET = object()


def auth_for(domain: str) -> str:
    return (
        f"mx.google.com; dkim=pass header.i=@{domain}; "
        f"spf=pass smtp.mailfrom={domain}; "
        f"dmarc=pass (p=NONE sp=NONE dis=NONE) header.from={domain}"
    )


def alert_body(
    amount: str = "₹299.00",
    sender: str = "Rahul Sharma",
    txn: Optional[str] = "FMPIB1234567",
    utr: Optional[str] = UTR,
    clock: Optional[str] = "10:15 AM",
    day: Optional[str] = "19 December 2026",
    balance: Optional[str] = "₹1,299.00",
    sep: str = " ",
) -> str:
    parts = [f"Hi! You have successfully received {amount} from {sender}"]
    if txn:
        parts.append(f"Transaction ID : {txn}")
    if clock and day:
        parts.append(f"Date : {clock} IST, {day}")
    if utr:
        parts.append(f"UTR : {utr}")
    if balance:
        parts.append(f"Updated Balance : {balance}")
    return sep.join(parts)


def build_mail(
    *,
    body: Optional[str] = None,
    html: str = "",
    sender: str = "alerts@famapp.in",
    date: Any = _UNSET,
    auth: Optional[str] = None,
    uid: str = "1",
    message_id: str = "<m1@famapp.in>",
    subject: str = "Money received",
) -> RawMail:
    if body is None and not html:
        body = alert_body()
    return RawMail(
        uid=uid,
        message_id=message_id,
        sender=sender,
        date=FRESH if date is _UNSET else date,
        subject=subject,
        text=body or "",
        html=html,
        auth_results=auth_for(sender.rsplit("@", 1)[-1]) if auth is None else auth,
    )


class FakeInbox:
    def __init__(self, mails: List[RawMail]) -> None:
        self.mails = list(mails)
        self.calls: list = []

    def recent(self, since, limit: int = 50) -> List[RawMail]:
        self.calls.append((since, limit))
        return self.mails[:limit]


def make_gateway(mails: List[RawMail], **options: Any):
    inbox = FakeInbox(mails)
    options.setdefault("clock", lambda: NOW.timestamp())
    return FamPayGateway("shop@fam", inbox=inbox, **options), inbox
