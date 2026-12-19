from __future__ import annotations

import asyncio
import re
import time
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Callable, Optional, Tuple

from .mail import GmailInbox
from .models import Payment, RawMail
from .parser import parse_payment
from .qr import qr_png, upi_uri

DEFAULT_SENDER_DOMAINS = ("famapp.in", "fampay.in")
_UTR = re.compile(r"\d{12}")
_TXN = re.compile(r"(?=.*[A-Z])[A-Z0-9]{8,32}")


def _amount(value: Any) -> Decimal:
    amount = Decimal(str(value))
    if amount <= 0:
        raise ValueError("amount must be positive")
    return amount.quantize(Decimal("0.01"))


def normalize_reference(value: Any) -> Optional[str]:
    reference = str(value).strip().upper()
    if _UTR.fullmatch(reference) or _TXN.fullmatch(reference):
        return reference
    return None


def _matches(payment: Payment, reference: str) -> bool:
    if _UTR.fullmatch(reference):
        return payment.utr == reference
    return (payment.transaction_id or "").upper() == reference


class FamPayGateway:
    def __init__(
        self,
        upi_id: str,
        *,
        inbox: Any,
        payee: str = "Payment",
        note: str = "",
        max_age: int = 1800,
        sender_domains: Tuple[str, ...] = DEFAULT_SENDER_DOMAINS,
        require_dmarc: bool = True,
        auth_host: str = "mx.google.com",
        scan_limit: int = 50,
        clock: Callable[[], float] = time.time,
    ) -> None:
        if not upi_id or not upi_id.strip():
            raise ValueError("upi_id is required")
        self.upi_id = upi_id.strip()
        self.inbox = inbox
        self.payee = payee
        self.note = note
        self.max_age = max_age
        self.sender_domains = tuple(d.lower().lstrip("@") for d in sender_domains)
        self.require_dmarc = require_dmarc
        self.auth_host = auth_host.lower()
        self.scan_limit = scan_limit
        self._clock = clock

    @classmethod
    def gmail(cls, upi_id: str, gmail: str, app_password: str, **options: Any) -> "FamPayGateway":
        return cls(upi_id, inbox=GmailInbox(gmail, app_password), **options)

    def payment_uri(self, amount: Any) -> str:
        return upi_uri(self.upi_id, f"{_amount(amount):.2f}", self.payee, self.note)

    def qr(self, amount: Any) -> bytes:
        return qr_png(self.payment_uri(amount))

    def _trusted(self, mail: RawMail) -> bool:
        domain = mail.sender.rsplit("@", 1)[-1]
        if self.sender_domains and not any(
            domain == d or domain.endswith("." + d) for d in self.sender_domains
        ):
            return False
        if not self.require_dmarc:
            return True
        header = " ".join(mail.auth_results.lower().split())
        return (
            header.startswith(self.auth_host)
            and "dmarc=pass" in header
            and f"header.from={domain}" in header
        )

    def check(self, reference: str, amount: Any) -> Optional[Payment]:
        reference = normalize_reference(reference)
        if reference is None:
            return None
        expected = _amount(amount)
        floor = self._clock() - self.max_age
        since = date.fromtimestamp(floor) - timedelta(days=1)
        for mail in self.inbox.recent(since, self.scan_limit):
            if mail.date is None or mail.date.timestamp() < floor:
                continue
            if not self._trusted(mail):
                continue
            payment = parse_payment(mail)
            if payment and payment.amount == expected and _matches(payment, reference):
                return payment
        return None

    async def acheck(self, reference: str, amount: Any) -> Optional[Payment]:
        return await asyncio.to_thread(self.check, reference, amount)
