"""Which address people reach: support for code emails, privacy for data requests.

Synthetic data and a fake provider call only. No email is sent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import account_server
import email_sender
import health_notify
from test_web_account_registration import _extract_otp, _post, beta_server  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
SUPPORT = "support@langstudyguard.com"
PRIVACY = "privacy@langstudyguard.com"
SENDER = "LangStudyGuard <noreply@notify.langstudyguard.com>"
EMAIL = "learner@example.com"


class _Accepted:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return b"{}"


@pytest.fixture
def resend(monkeypatch):
    """Resend configured as on the server, with the provider call captured."""
    calls = []

    def capture(request, timeout=None):
        calls.append((request.full_url, json.loads(request.data.decode("utf-8"))))
        return _Accepted()

    monkeypatch.setenv("EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("RESEND_API_KEY", "synthetic_test_key_never_real")
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    monkeypatch.delenv("EMAIL_REPLY_TO", raising=False)

    # Replace urllib for email_sender alone: the test client needs the real one.
    real = email_sender.urllib
    fake = SimpleNamespace(
        error=real.error,
        request=SimpleNamespace(Request=real.request.Request, urlopen=capture),
    )
    monkeypatch.setattr(email_sender, "urllib", fake)
    return calls


def _register(server):
    return _post(
        f"{server['base']}/api/register",
        {"email": EMAIL, "password": "SyntheticPass123", "age_confirmed_18_plus": True},
    )


def _signed_in(server):
    status, body = _register(server)
    assert status == 200
    code = _extract_otp(server["mailer"].messages[-1])
    status, body = _post(
        f"{server['base']}/api/verify-email",
        {"email": EMAIL, "tx_id": body["tx_id"], "code": code},
    )
    assert status == 200
    return body["token"]


@pytest.mark.parametrize(
    "configured, expected",
    [
        (None, SUPPORT),
        ("", SUPPORT),
        ("help@example.com", "help@example.com"),
    ],
)
def test_both_code_emails_carry_the_reply_address(
    beta_server, resend, monkeypatch, configured, expected  # noqa: F811
):
    """Registration and password reset, through the HTTP routes."""
    token = _signed_in(beta_server)
    assert token
    _post(f"{beta_server['base']}/api/logout", {}, token=token)

    if configured is not None:
        monkeypatch.setenv("EMAIL_REPLY_TO", configured)
    monkeypatch.setattr(account_server, "_EMAIL_SENDER_OVERRIDE", None)

    status, _ = _post(
        f"{beta_server['base']}/api/register",
        {
            "email": "second@example.com",
            "password": "SyntheticPass123",
            "age_confirmed_18_plus": True,
        },
    )
    assert status == 200
    status, _ = _post(
        f"{beta_server['base']}/api/password-reset/request", {"email": EMAIL}
    )
    assert status == 200

    assert [url for url, _ in resend] == [email_sender.ResendEmailSender.API_URL] * 2
    registration, reset = (payload for _, payload in resend)
    assert registration["to"] == ["second@example.com"]
    assert reset["to"] == [EMAIL]
    assert registration["subject"] != reset["subject"]
    for payload in (registration, reset):
        assert payload["reply_to"] == expected
        assert payload["from"] == SENDER
        assert set(payload) == {"from", "to", "subject", "text", "html", "reply_to"}
        assert re.search(r"\b[0-9]{6}\b", payload["text"])
        assert "15 minutes" in payload["text"]


@pytest.mark.parametrize("request_type", ["access", "deletion"])
def test_data_requests_answer_with_the_privacy_address(
    beta_server, request_type  # noqa: F811
):
    token = _signed_in(beta_server)
    status, body = _post(
        f"{beta_server['base']}/api/account/data-request",
        {"request_type": request_type},
        token=token,
    )
    assert status == 200
    # The website reads request_id and contact: the fields must stay as they are.
    assert set(body) == {
        "ok", "request_id", "request_type", "status", "created_at", "contact",
    }
    assert body["contact"] == PRIVACY
    assert body["request_type"] == request_type
    assert body["status"] == "received"


def test_the_reply_address_setting_does_not_change_the_privacy_address(
    beta_server, monkeypatch  # noqa: F811
):
    monkeypatch.setenv("EMAIL_REPLY_TO", "help@example.com")
    token = _signed_in(beta_server)
    _, body = _post(
        f"{beta_server['base']}/api/account/data-request",
        {"request_type": "access"},
        token=token,
    )
    assert body["contact"] == PRIVACY


def test_the_example_file_matches_the_code():
    text = (ROOT / "deploy/hetzner/server.env.example").read_text(encoding="utf-8")
    assert re.findall(r"^#? ?EMAIL_REPLY_TO=(.*)$", text, re.M) == [
        email_sender.DEFAULT_EMAIL_REPLY_TO
    ]
    assert re.findall(r"^#? ?EMAIL_FROM=(.*)$", text, re.M) == [
        email_sender.DEFAULT_EMAIL_FROM
    ]


def test_no_personal_mailbox_in_the_server_code():
    script = (ROOT / "deploy/hetzner/deploy_lemmatize_update.sh").read_text(encoding="utf-8")
    listed = re.search(r"^PUBLIC_BETA_FILES=\((.*?)^\)", script, re.M | re.S).group(1).split()
    assert "account_server.py" in listed and "email_sender.py" in listed
    deploy = [path for path in (ROOT / "deploy").rglob("*") if path.is_file()]
    for path in [ROOT / "app" / name for name in listed] + deploy:
        assert b"@gmail.com" not in path.read_bytes(), path


def test_operational_alerts_do_not_use_the_public_addresses(monkeypatch):
    """The health report goes from and to the addresses in the server's own files."""
    monkeypatch.setenv("EMAIL_REPLY_TO", SUPPORT)
    sent = []

    def capture(request, timeout=None):
        sent.append((request.full_url, json.loads(request.data.decode("utf-8"))))
        return _Accepted()

    health_notify.brevo_post(
        "synthetic", "ops-from@example.com", "ops-to@example.com", "Report", opener=capture
    )("all fine")
    assert sent == [
        (
            "https://api.brevo.com/v3/smtp/email",
            {
                "sender": {"email": "ops-from@example.com"},
                "to": [{"email": "ops-to@example.com"}],
                "subject": "Report",
                "textContent": "all fine",
            },
        )
    ]
