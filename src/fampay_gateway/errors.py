class GatewayError(Exception):
    pass


class NoFreeAmount(GatewayError):
    pass


class MailboxError(GatewayError):
    pass


class MailboxAuthError(MailboxError):
    pass
