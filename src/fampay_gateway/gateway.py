from __future__ import annotations

import asyncio
import random
import threading
import time
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Callable, Dict, Optional, Tuple

from .errors import NoFreeAmount
from .mail import GmailInbox
from .models import Order, Payment, RawMail
from .parser import parse_payment
from .qr import qr_png, upi_uri

DEFAULT_SENDER_DOMAINS = ("famapp.in", "fampay.in")
RESERVE_GRACE = 300


def _rupees(value: Any) -> Decimal:
    amount = Decimal(str(value))
    if amount <= 0 or amount != amount.to_integral_value():
        raise ValueError("base amount must be a positive whole number of rupees")
    return amount.quantize(Decimal("1"))


class FamPayGateway:
    def __init__(
        self,
        upi_id: str,
        *,
        inbox: Any,
        payee: str = "Payment",
        note: str = "",
        order_ttl: int = 900,
        clock_skew: int = 60,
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
        self.order_ttl = order_ttl
        self.clock_skew = clock_skew
        self.sender_domains = tuple(d.lower().lstrip("@") for d in sender_domains)
        self.require_dmarc = require_dmarc
        self.auth_host = auth_host.lower()
        self.scan_limit = scan_limit
        self._clock = clock
        self._orders: Dict[Any, Order] = {}
        self._reserved: Dict[Decimal, float] = {}
        self._lock = threading.Lock()

    @classmethod
    def gmail(cls, upi_id: str, gmail: str, app_password: str, **options: Any) -> "FamPayGateway":
        return cls(upi_id, inbox=GmailInbox(gmail, app_password), **options)

    def _purge(self, now: float) -> None:
        for owner in [o for o, order in self._orders.items() if order.expires_at <= now]:
            del self._orders[owner]
        for amount in [a for a, until in self._reserved.items() if until <= now]:
            del self._reserved[amount]

    def create_order(self, owner: Any, amount: Any, payload: Any = None) -> Order:
        base = _rupees(amount)
        now = self._clock()
        with self._lock:
            self._purge(now)
            current = self._orders.pop(owner, None)
            if current and current.base == base:
                self._orders[owner] = current
                return current
            free = [
                candidate
                for candidate in (base + Decimal(paise) / 100 for paise in range(1, 100))
                if candidate not in self._reserved
            ]
            if not free:
                raise NoFreeAmount(f"all paise slots for {base} are in use")
            chosen = random.choice(free)
            order = Order(
                owner=owner,
                base=base,
                amount=chosen,
                created_at=now,
                expires_at=now + self.order_ttl,
                payload=payload,
            )
            self._orders[owner] = order
            self._reserved[chosen] = order.expires_at + RESERVE_GRACE
            return order

    def get_order(self, owner: Any) -> Optional[Order]:
        with self._lock:
            self._purge(self._clock())
            return self._orders.get(owner)

    def drop_order(self, owner: Any) -> None:
        with self._lock:
            self._orders.pop(owner, None)

    def payment_uri(self, order: Order) -> str:
        return upi_uri(self.upi_id, order.amount_str, self.payee, self.note)

    def qr(self, order: Order) -> bytes:
        return qr_png(self.payment_uri(order))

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

    def check(self, order: Order) -> Optional[Payment]:
        now = self._clock()
        if order.expires_at <= now:
            return None
        since = date.fromtimestamp(order.created_at) - timedelta(days=1)
        floor = order.created_at - self.clock_skew
        for mail in self.inbox.recent(since, self.scan_limit):
            if mail.date is None or mail.date.timestamp() < floor:
                continue
            if not self._trusted(mail):
                continue
            payment = parse_payment(mail)
            if payment and payment.amount == order.amount:
                return payment
        return None

    async def acheck(self, order: Order) -> Optional[Payment]:
        return await asyncio.to_thread(self.check, order)
