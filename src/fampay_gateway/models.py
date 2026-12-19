from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional


@dataclass(frozen=True)
class RawMail:
    uid: str
    message_id: str
    sender: str
    date: Optional[datetime]
    subject: str
    text: str
    html: str
    auth_results: str


@dataclass(frozen=True)
class Payment:
    amount: Decimal
    sender: str
    transaction_id: Optional[str]
    utr: Optional[str]
    paid_at: Optional[datetime]
    balance: Optional[Decimal]
    mail_id: str

    @property
    def reference(self) -> str:
        return self.utr or self.transaction_id or f"mail:{self.mail_id}"
