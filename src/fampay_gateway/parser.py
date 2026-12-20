from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from html import unescape
from typing import Optional

from .models import Payment, RawMail

IST = timezone(timedelta(hours=5, minutes=30))

_MONEY = r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d+)?)"
_RECEIVED = re.compile(
    rf"successfully received\s*{_MONEY}\s*from\s+(.+?)"
    r"(?=\s+(?:Transaction ID|Date|UTR|Updated Balance)\b|$)",
    re.IGNORECASE,
)
_TXN = re.compile(r"Transaction ID\s*:\s*([A-Za-z0-9]+)", re.IGNORECASE)
_UTR = re.compile(r"\bUTR\s*:\s*(\d{12})\b", re.IGNORECASE)
_DATE = re.compile(
    r"Date\s*:\s*(\d{1,2}:\d{2}\s*[AP]M)\s*IST,?\s*(\d{1,2}\s+[A-Za-z]+\s+\d{4})",
    re.IGNORECASE,
)
_BALANCE = re.compile(rf"Updated Balance\s*:\s*{_MONEY}", re.IGNORECASE)
_BREAKS = re.compile(r"<\s*(?:br|/p|/div|/tr|/li)\b[^>]*>", re.IGNORECASE)
_TAGS = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.IGNORECASE | re.DOTALL)


def _plain(mail: RawMail) -> str:
    if mail.text.strip():
        return mail.text
    return _TAGS.sub(" ", _BREAKS.sub("\n", mail.html))


def plain_text(mail: RawMail) -> str:
    return re.sub(r"\s+", " ", unescape(_plain(mail))).strip()


def _money(raw: str) -> Optional[Decimal]:
    try:
        return Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None


def _paid_at(match: Optional[re.Match]) -> Optional[datetime]:
    if not match:
        return None
    clock = match.group(1).upper().replace(" ", "")
    day = " ".join(match.group(2).split())
    try:
        naive = datetime.strptime(f"{day} {clock}", "%d %B %Y %I:%M%p")
    except ValueError:
        return None
    return naive.replace(tzinfo=IST)


def parse_payment(mail: RawMail) -> Optional[Payment]:
    text = plain_text(mail)
    received = _RECEIVED.search(text)
    if not received:
        return None
    amount = _money(received.group(1))
    if amount is None or amount <= 0:
        return None
    txn = _TXN.search(text)
    utr = _UTR.search(text)
    balance = _BALANCE.search(text)
    return Payment(
        amount=amount,
        sender=received.group(2).strip(),
        transaction_id=txn.group(1) if txn else None,
        utr=utr.group(1) if utr else None,
        paid_at=_paid_at(_DATE.search(text)),
        balance=_money(balance.group(1)) if balance else None,
        mail_id=mail.message_id or mail.uid,
    )
