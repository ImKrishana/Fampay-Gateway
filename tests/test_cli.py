from datetime import date, timedelta

import pytest

from fampay_gateway import __main__ as cli
from support import alert_body, build_mail


class StubInbox:
    instances = []

    def __init__(self, user, password):
        self.user = user
        self.password = password
        self.args = None
        StubInbox.instances.append(self)

    def recent(self, since, count):
        self.args = (since, count)
        return [
            build_mail(body=alert_body()),
            build_mail(body="just a newsletter", subject="Hello"),
        ]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("GMAIL", raising=False)
    monkeypatch.delenv("GMAIL_APP_PASSWORD", raising=False)
    StubInbox.instances = []
    monkeypatch.setattr(cli, "GmailInbox", StubInbox)


@pytest.mark.parametrize(
    "argv",
    [["prog"], ["prog", "run"], ["prog", "inspect", "abc"]],
)
def test_bad_arguments_print_usage(argv, capsys, monkeypatch):
    monkeypatch.setenv("GMAIL", "me@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "pw")
    assert cli.main(argv) == 2
    assert "usage" in capsys.readouterr().err


@pytest.mark.parametrize("missing", ["GMAIL", "GMAIL_APP_PASSWORD"])
def test_missing_credentials_print_usage(missing, capsys, monkeypatch):
    for name in ("GMAIL", "GMAIL_APP_PASSWORD"):
        if name != missing:
            monkeypatch.setenv(name, "value")
    assert cli.main(["prog", "inspect"]) == 2
    assert "usage" in capsys.readouterr().err
    assert StubInbox.instances == []


def test_inspect_prints_parsed_and_unparsed_mails(capsys, monkeypatch):
    monkeypatch.setenv("GMAIL", "me@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "pw")
    assert cli.main(["prog", "inspect", "5"]) == 0
    out = capsys.readouterr().out
    assert "from=alerts@famapp.in" in out
    assert "parsed=Payment(" in out
    assert "123456789012" in out
    assert "parsed=not a credit alert" in out
    inbox = StubInbox.instances[-1]
    assert (inbox.user, inbox.password) == ("me@gmail.com", "pw")
    assert inbox.args == (date.today() - timedelta(days=7), 5)


def test_inspect_defaults_to_ten_mails(monkeypatch):
    monkeypatch.setenv("GMAIL", "me@gmail.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "pw")
    assert cli.main(["prog", "inspect"]) == 0
    assert StubInbox.instances[-1].args[1] == 10
