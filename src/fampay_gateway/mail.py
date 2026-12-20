from __future__ import annotations

import imaplib
from datetime import date
from typing import List

from .errors import MailboxAuthError, MailboxError
from .models import RawMail


class GmailInbox:
    def __init__(
        self,
        user: str,
        app_password: str,
        host: str = "imap.gmail.com",
        folder: str = "INBOX",
    ) -> None:
        user = user.strip()
        self.user = user if "@" in user else f"{user}@gmail.com"
        self.password = app_password.replace(" ", "")
        self.host = host
        self.folder = folder

    def recent(self, since: date, limit: int = 50) -> List[RawMail]:
        from imap_tools import AND, MailBox
        from imap_tools.errors import ImapToolsError, MailboxLoginError

        try:
            with MailBox(self.host).login(self.user, self.password, self.folder) as box:
                return [
                    self._raw(msg)
                    for msg in box.fetch(
                        AND(date_gte=since), limit=limit, reverse=True, mark_seen=False
                    )
                ]
        except MailboxLoginError as exc:
            raise MailboxAuthError(str(exc)) from exc
        except (ImapToolsError, imaplib.IMAP4.error, OSError) as exc:
            raise MailboxError(str(exc)) from exc

    @staticmethod
    def _raw(msg) -> RawMail:
        auth = msg.headers.get("authentication-results") or ("",)
        message_id = (msg.headers.get("message-id") or (str(msg.uid),))[0].strip()
        return RawMail(
            uid=str(msg.uid),
            message_id=message_id,
            sender=(msg.from_ or "").lower(),
            date=msg.date,
            subject=msg.subject or "",
            text=msg.text or "",
            html=msg.html or "",
            auth_results=auth[0],
        )
