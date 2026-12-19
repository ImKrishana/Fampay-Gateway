from .errors import GatewayError, MailboxAuthError, MailboxError
from .gateway import DEFAULT_SENDER_DOMAINS, FamPayGateway, normalize_reference
from .mail import GmailInbox
from .models import Payment, RawMail
from .parser import parse_payment
from .qr import qr_png, upi_uri

__version__ = "2.1.0"

__all__ = [
    "DEFAULT_SENDER_DOMAINS",
    "FamPayGateway",
    "GatewayError",
    "GmailInbox",
    "MailboxAuthError",
    "MailboxError",
    "Payment",
    "RawMail",
    "normalize_reference",
    "parse_payment",
    "qr_png",
    "upi_uri",
]
