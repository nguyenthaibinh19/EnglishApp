"""Transactional email delivery abstraction for LangStudyGuard account flows.

Design principles:
- Provider-agnostic interface (:class:`EmailSender`) with a fail-closed default
  (:class:`DisabledEmailSender`) and a Resend HTTPS implementation
  (:class:`ResendEmailSender`).
- Never logs OTP codes, API keys, or recipient credentials.
- Never sends real emails unless ``EMAIL_PROVIDER=resend`` and
  ``RESEND_API_KEY`` are explicitly configured in the server environment.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import List, Optional


DEFAULT_EMAIL_FROM = "LangStudyGuard <noreply@notify.langstudyguard.com>"
DEFAULT_EMAIL_REPLY_TO = "support@langstudyguard.com"


class EmailDeliveryError(RuntimeError):
    """Raised when transactional email delivery is unconfigured or fails."""


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text: str
    html: str
    purpose: str  # "register" | "password_reset"


class EmailSender:
    """Abstract transactional email sender."""

    def send(self, message: EmailMessage) -> None:
        raise NotImplementedError


class DisabledEmailSender(EmailSender):
    """Fail-closed sender used when no email provider is configured."""

    def send(self, message: EmailMessage) -> None:
        raise EmailDeliveryError("Transactional email delivery is not configured.")


class MemoryEmailSender(EmailSender):
    """In-memory sender for automated tests (never touches the network)."""

    def __init__(self) -> None:
        self.messages: List[EmailMessage] = []

    def send(self, message: EmailMessage) -> None:
        self.messages.append(message)

    def clear(self) -> None:
        self.messages.clear()


class ResendEmailSender(EmailSender):
    """Transactional email sender backed by the Resend REST API."""

    API_URL = "https://api.resend.com/emails"

    def __init__(
        self,
        *,
        api_key: str,
        from_address: str,
        reply_to: str = DEFAULT_EMAIL_REPLY_TO,
        timeout_seconds: float = 10.0,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._from_address = (from_address or "").strip()
        self._reply_to = (reply_to or "").strip()
        self._timeout = max(2.0, float(timeout_seconds))
        if not self._api_key or not self._from_address:
            raise EmailDeliveryError("Resend email configuration is incomplete.")

    def send(self, message: EmailMessage) -> None:
        payload = {
            "from": self._from_address,
            "to": [message.to],
            "subject": message.subject,
            "text": message.text,
            "html": message.html,
        }
        if self._reply_to:
            payload["reply_to"] = self._reply_to
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.API_URL,
            data=data,
            method="POST",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
                "User-Agent": "LangStudyGuard-AccountServer/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                status = getattr(resp, "status", 200)
                if status < 200 or status >= 300:
                    raise EmailDeliveryError(f"Email provider returned HTTP {status}.")
        except urllib.error.HTTPError as err:
            raise EmailDeliveryError(
                f"Email provider rejected request (HTTP {err.code})."
            ) from err
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            raise EmailDeliveryError("Email provider unreachable.") from err


def build_sender_from_env() -> EmailSender:
    """Build an EmailSender from environment variables (fail-closed by default)."""
    provider = (os.getenv("EMAIL_PROVIDER") or "").strip().lower()
    if not provider or provider in ("disabled", "none", "off"):
        return DisabledEmailSender()
    if provider == "resend":
        api_key = (os.getenv("RESEND_API_KEY") or "").strip()
        from_address = (os.getenv("EMAIL_FROM") or DEFAULT_EMAIL_FROM).strip()
        reply_to = (os.getenv("EMAIL_REPLY_TO") or DEFAULT_EMAIL_REPLY_TO).strip()
        if not api_key or not from_address:
            return DisabledEmailSender()
        return ResendEmailSender(
            api_key=api_key, from_address=from_address, reply_to=reply_to
        )
    return DisabledEmailSender()


def build_verification_email(
    to_email: str,
    code: str,
    *,
    expires_minutes: int = 15,
    lang: str = "en",
) -> EmailMessage:
    """Compose a registration verification OTP email (EN or VI)."""
    is_vi = (lang or "").strip().lower().startswith("vi")
    if is_vi:
        subject = "Mã xác nhận đăng ký LangStudyGuard"
        text = (
            "Xin chào,\n\n"
            f"Mã xác nhận tài khoản LangStudyGuard của bạn là: {code}\n\n"
            f"Mã này có hiệu lực trong {expires_minutes} phút và chỉ dùng một lần.\n"
            "Nếu bạn không yêu cầu tạo tài khoản, hãy bỏ qua email này.\n\n"
            "LangStudyGuard"
        )
        html = (
            "<div style=\"font-family:system-ui,-apple-system,sans-serif;color:#1D2433;max-width:480px;margin:0 auto;padding:24px\">"
            "<p style=\"margin:0 0 12px\">Xin chào,</p>"
            "<p style=\"margin:0 0 16px\">Mã xác nhận tài khoản <strong>LangStudyGuard</strong> của bạn là:</p>"
            f"<div style=\"font-family:monospace;font-size:28px;font-weight:700;letter-spacing:6px;background:#EDF1F7;color:#283D6B;padding:16px 20px;border-radius:8px;text-align:center\">{code}</div>"
            f"<p style=\"margin:16px 0 8px;font-size:14px;color:#4E5768\">Mã có hiệu lực trong {expires_minutes} phút và chỉ dùng một lần.</p>"
            "<p style=\"margin:0;font-size:13px;color:#6E7787\">Nếu bạn không yêu cầu tạo tài khoản, hãy bỏ qua email này.</p>"
            "</div>"
        )
    else:
        subject = "Your LangStudyGuard verification code"
        text = (
            "Hello,\n\n"
            f"Your LangStudyGuard account verification code is: {code}\n\n"
            f"This code expires in {expires_minutes} minutes and can only be used once.\n"
            "If you did not request an account, you can safely ignore this email.\n\n"
            "LangStudyGuard"
        )
        html = (
            "<div style=\"font-family:system-ui,-apple-system,sans-serif;color:#1D2433;max-width:480px;margin:0 auto;padding:24px\">"
            "<p style=\"margin:0 0 12px\">Hello,</p>"
            "<p style=\"margin:0 0 16px\">Your <strong>LangStudyGuard</strong> account verification code is:</p>"
            f"<div style=\"font-family:monospace;font-size:28px;font-weight:700;letter-spacing:6px;background:#EDF1F7;color:#283D6B;padding:16px 20px;border-radius:8px;text-align:center\">{code}</div>"
            f"<p style=\"margin:16px 0 8px;font-size:14px;color:#4E5768\">This code expires in {expires_minutes} minutes and can only be used once.</p>"
            "<p style=\"margin:0;font-size:13px;color:#6E7787\">If you did not request an account, you can safely ignore this email.</p>"
            "</div>"
        )
    return EmailMessage(
        to=to_email,
        subject=subject,
        text=text,
        html=html,
        purpose="register",
    )


def build_password_reset_email(
    to_email: str,
    code: str,
    *,
    expires_minutes: int = 15,
    lang: str = "en",
) -> EmailMessage:
    """Compose a password-reset OTP email (EN or VI)."""
    is_vi = (lang or "").strip().lower().startswith("vi")
    if is_vi:
        subject = "Mã đặt lại mật khẩu LangStudyGuard"
        text = (
            "Xin chào,\n\n"
            f"Mã đặt lại mật khẩu LangStudyGuard của bạn là: {code}\n\n"
            f"Mã này có hiệu lực trong {expires_minutes} phút và chỉ dùng một lần.\n"
            "Sau khi đặt lại mật khẩu, mọi phiên đăng nhập cũ sẽ bị đăng xuất.\n"
            "Nếu bạn không yêu cầu đặt lại mật khẩu, hãy bỏ qua email này.\n\n"
            "LangStudyGuard"
        )
        html = (
            "<div style=\"font-family:system-ui,-apple-system,sans-serif;color:#1D2433;max-width:480px;margin:0 auto;padding:24px\">"
            "<p style=\"margin:0 0 12px\">Xin chào,</p>"
            "<p style=\"margin:0 0 16px\">Mã đặt lại mật khẩu <strong>LangStudyGuard</strong> của bạn là:</p>"
            f"<div style=\"font-family:monospace;font-size:28px;font-weight:700;letter-spacing:6px;background:#EDF1F7;color:#283D6B;padding:16px 20px;border-radius:8px;text-align:center\">{code}</div>"
            f"<p style=\"margin:16px 0 8px;font-size:14px;color:#4E5768\">Mã có hiệu lực trong {expires_minutes} phút và chỉ dùng một lần. Mọi phiên đăng nhập cũ sẽ bị đăng xuất sau khi đổi mật khẩu.</p>"
            "<p style=\"margin:0;font-size:13px;color:#6E7787\">Nếu bạn không yêu cầu đặt lại mật khẩu, hãy bỏ qua email này.</p>"
            "</div>"
        )
    else:
        subject = "Your LangStudyGuard password reset code"
        text = (
            "Hello,\n\n"
            f"Your LangStudyGuard password reset code is: {code}\n\n"
            f"This code expires in {expires_minutes} minutes and can only be used once.\n"
            "All existing sessions will be signed out after the password is reset.\n"
            "If you did not request a password reset, you can safely ignore this email.\n\n"
            "LangStudyGuard"
        )
        html = (
            "<div style=\"font-family:system-ui,-apple-system,sans-serif;color:#1D2433;max-width:480px;margin:0 auto;padding:24px\">"
            "<p style=\"margin:0 0 12px\">Hello,</p>"
            "<p style=\"margin:0 0 16px\">Your <strong>LangStudyGuard</strong> password reset code is:</p>"
            f"<div style=\"font-family:monospace;font-size:28px;font-weight:700;letter-spacing:6px;background:#EDF1F7;color:#283D6B;padding:16px 20px;border-radius:8px;text-align:center\">{code}</div>"
            f"<p style=\"margin:16px 0 8px;font-size:14px;color:#4E5768\">This code expires in {expires_minutes} minutes and can only be used once. All existing sessions will be signed out after the password is reset.</p>"
            "<p style=\"margin:0;font-size:13px;color:#6E7787\">If you did not request a password reset, you can safely ignore this email.</p>"
            "</div>"
        )
    return EmailMessage(
        to=to_email,
        subject=subject,
        text=text,
        html=html,
        purpose="password_reset",
    )
