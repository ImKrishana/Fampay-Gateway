import imaplib
import sys
import types
from datetime import date, datetime
from types import SimpleNamespace

import pytest

from fampay_gateway import GatewayError, GmailInbox, MailboxAuthError, MailboxError, RawMail
from fampay_gateway.parser import IST


def fake_msg(**overrides):
    base = {
        "uid": 42,
        "from_": "Alerts@FamApp.in",
        "date": datetime(2026, 12, 19, 10, 15, tzinfo=IST),
        "subject": "Money received",
        "text": "body",
        "html": "<p>body</p>",
        "headers": {
            "authentication-results": ("mx.google.com; dmarc=pass",),
            "message-id": ("  <abc@famapp.in> ",),
        },
    }
    base.update(overrides)
    return SimpleNamespace(**base)


@pytest.fixture
def fake_imap(monkeypatch):
    class ImapToolsError(Exception):
        pass

    class MailboxLoginError(ImapToolsError):
        pass

    state = SimpleNamespace(
        messages=[],
        login_error=None,
        fetch_error=None,
        host=None,
        login_args=None,
        fetch_args=None,
        ImapToolsError=ImapToolsError,
        MailboxLoginError=MailboxLoginError,
    )

    class Box:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def fetch(self, criteria, **kwargs):
            if state.fetch_error:
                raise state.fetch_error
            state.fetch_args = (criteria, kwargs)
            return iter(state.messages)

    class MailBox:
        def __init__(self, host):
            state.host = host

        def login(self, user, password, folder):
            if state.login_error:
                raise state.login_error
            state.login_args = (user, password, folder)
            return Box()

    errors = types.ModuleType("imap_tools.errors")
    errors.ImapToolsError = ImapToolsError
    errors.MailboxLoginError = MailboxLoginError
    root = types.ModuleType("imap_tools")
    root.AND = lambda **kwargs: kwargs
    root.MailBox = MailBox
    root.errors = errors
    monkeypatch.setitem(sys.modules, "imap_tools", root)
    monkeypatch.setitem(sys.modules, "imap_tools.errors", errors)
    return state


def test_bare_username_gets_gmail_domain():
    inbox = GmailInbox("  shop  ", "abcd efgh ijkl mnop")
    assert inbox.user == "shop@gmail.com"
    assert inbox.password == "abcdefghijklmnop"


def test_full_address_is_kept():
    assert GmailInbox("me@example.com", "x").user == "me@example.com"


def test_raw_maps_all_fields():
    raw = GmailInbox._raw(fake_msg())
    assert raw == RawMail(
        uid="42",
        message_id="<abc@famapp.in>",
        sender="alerts@famapp.in",
        date=datetime(2026, 12, 19, 10, 15, tzinfo=IST),
        subject="Money received",
        text="body",
        html="<p>body</p>",
        auth_results="mx.google.com; dmarc=pass",
    )


def test_raw_handles_missing_values():
    raw = GmailInbox._raw(
        fake_msg(from_=None, subject=None, text=None, html=None, headers={})
    )
    assert raw.sender == ""
    assert raw.subject == ""
    assert raw.text == ""
    assert raw.html == ""
    assert raw.message_id == "42"
    assert raw.auth_results == ""


def test_recent_returns_raw_mails_and_uses_expected_arguments(fake_imap):
    fake_imap.messages = [fake_msg(uid=1), fake_msg(uid=2)]
    since = date(2026, 12, 18)
    mails = GmailInbox("shop", "pw pw").recent(since, 10)
    assert [m.uid for m in mails] == ["1", "2"]
    assert all(isinstance(m, RawMail) for m in mails)
    assert fake_imap.host == "imap.gmail.com"
    assert fake_imap.login_args == ("shop@gmail.com", "pwpw", "INBOX")
    assert fake_imap.fetch_args == (
        {"date_gte": since},
        {"limit": 10, "reverse": True, "mark_seen": False},
    )


def test_recent_honours_custom_host_and_folder(fake_imap):
    GmailInbox("a@b.com", "x", host="imap.example.org", folder="Alerts").recent(date.today())
    assert fake_imap.host == "imap.example.org"
    assert fake_imap.login_args[2] == "Alerts"


def test_login_failure_maps_to_auth_error(fake_imap):
    original = fake_imap.MailboxLoginError("bad credentials")
    fake_imap.login_error = original
    with pytest.raises(MailboxAuthError) as info:
        GmailInbox("shop", "pw").recent(date.today())
    assert isinstance(info.value, GatewayError)
    assert info.value.__cause__ is original


def test_other_imap_tools_errors_map_to_mailbox_error(fake_imap):
    fake_imap.fetch_error = fake_imap.ImapToolsError("fetch failed")
    with pytest.raises(MailboxError) as info:
        GmailInbox("shop", "pw").recent(date.today())
    assert not isinstance(info.value, MailboxAuthError)


@pytest.mark.parametrize("error", [OSError("network down"), imaplib.IMAP4.error("bye")])
def test_network_and_protocol_errors_map_to_mailbox_error(fake_imap, error):
    fake_imap.login_error = error
    with pytest.raises(MailboxError) as info:
        GmailInbox("shop", "pw").recent(date.today())
    assert not isinstance(info.value, MailboxAuthError)
    assert info.value.__cause__ is error
