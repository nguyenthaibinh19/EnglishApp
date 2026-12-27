"""Server tài khoản. API key chỉ đọc từ .env trên máy dev/VPS, không gửi cho người học.

Chạy server:
    python account_server.py

Quản trị tài khoản CLI:
    python account_server.py add ten_tai_khoan
    python account_server.py password ten_tai_khoan
    python account_server.py list
    python account_server.py disable ten_tai_khoan
    python account_server.py cleanup [--apply]
"""

from __future__ import annotations

import getpass
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import account_store
import ai_quota
import ai_teacher
import auth_limits
import config
import email_sender
import languages
import lemmatize_quota
import sync_http
from ai.base import sanitize_lemmatize_ai_payload

# 0.0.0.0 khi chạy trên máy dev. Trên VPS, systemd đặt 127.0.0.1 để chỉ Caddy được vào.
HOST = (os.getenv("ACCOUNT_BIND") or "0.0.0.0").strip() or "0.0.0.0"
PORT = int(os.getenv("ACCOUNT_PORT") or "8765")
_MAX_BODY = 80_000
_LEMMATIZE_MAX_BODY = 8_192
_AUTH_MAX_BODY = 4_096
_PUBLIC_CONTACT_EMAIL = "privacy@langstudyguard.com"

# Backward-compatible aliases for tests that instantiate a custom lemmatize guard.
_LemmatizeUsageGuard = lemmatize_quota.PersistentLemmatizeGuard
_LEMMATIZE_GUARD = lemmatize_quota.build_default_guard()

# Shared persistent AI quota guard across ALL 5 AI endpoints + emergency kill switch.
_AI_QUOTA_GUARD = ai_quota.build_default_guard()

# Persistent auth abuse + segregated daily email capacity guard.
_AUTH_ABUSE_GUARD = auth_limits.build_default_guard()

# Optional overrideable transactional email sender (None => build_sender_from_env()).
_EMAIL_SENDER_OVERRIDE = None


def _get_email_sender() -> email_sender.EmailSender:
    if _EMAIL_SENDER_OVERRIDE is not None:
        return _EMAIL_SENDER_OVERRIDE
    return email_sender.build_sender_from_env()


def _public_registration_enabled() -> bool:
    """Fail closed: public registration is disabled unless explicitly set to '1' or 'true'."""
    raw = (os.getenv("PUBLIC_REGISTRATION_ENABLED") or "").strip().lower()
    return raw in ("1", "true")


def _reset_lemmatize_guard(*, clear_db: bool = True) -> None:
    """Test helper to clear /api/lemmatize and shared AI quota state."""
    _LEMMATIZE_GUARD.reset(clear_db=clear_db)
    _AI_QUOTA_GUARD.reset(clear_db=clear_db)


def _reset_all_guards(*, clear_db: bool = True) -> None:
    """Test helper to clear all quota and auth rate-limit guards."""
    _LEMMATIZE_GUARD.reset(clear_db=clear_db)
    _AI_QUOTA_GUARD.reset(clear_db=clear_db)
    _AUTH_ABUSE_GUARD.reset(clear_db=clear_db)


def _trusted_proxy_ips() -> frozenset[str]:
    raw = (os.getenv("TRUSTED_PROXY_IPS") or "127.0.0.1,::1").strip()
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


def _extract_client_ip(peer_ip: str, headers) -> str:
    """Extract client IP using trusted proxy rules only.

    Never trusts client-supplied forwarding headers unless the direct peer socket
    is in ``TRUSTED_PROXY_IPS`` (default ``127.0.0.1,::1`` for Caddy loopback).
    When behind Caddy, prefers ``X-Real-IP`` (set unconditionally via Caddy
    ``header_up X-Real-IP {remote_host}``); otherwise takes the rightmost
    non-trusted hop in ``X-Forwarded-For``.
    """
    peer = (peer_ip or "").strip() or "unknown"
    trusted = _trusted_proxy_ips()
    if peer not in trusted:
        return peer
    real_ip = (headers.get("X-Real-IP") or "").strip()
    if real_ip and len(real_ip) <= 64 and "\n" not in real_ip and "\r" not in real_ip:
        return real_ip
    xff = (headers.get("X-Forwarded-For") or "").strip()
    if xff:
        hops = [part.strip() for part in xff.split(",") if part.strip()]
        for candidate in reversed(hops):
            if candidate not in trusted and len(candidate) <= 64:
                return candidate
    return peer


def _bearer(header: str) -> str:
    value = (header or "").strip()
    if value.lower().startswith("bearer "):
        return value[7:].strip()
    return ""


def _public_session_payload(user: dict) -> dict:
    return {
        "user_id": int(user["id"]),
        "username": user["username"],
        "email": user.get("email") or "",
        "email_verified": bool(user.get("email_verified", False)),
        "plan_tier": user.get("plan_tier") or "beta_pilot",
        "ai_enabled": bool(user.get("ai_enabled", True)),
        "sync_enabled": bool(user.get("sync_enabled", True)),
        "research_opt_in": bool(user.get("research_opt_in", False)),
        "research_opt_in_updated_at": user.get("research_opt_in_updated_at") or "",
        "age_confirmed_18_plus": bool(user.get("age_confirmed_18_plus", False)),
        "age_confirmed_at": user.get("age_confirmed_at") or "",
        "created_at": user.get("created_at") or "",
    }


_AUTH_PUBLIC_PATHS = frozenset(
    {
        "/api/login",
        "/api/register",
        "/api/verify-email",
        "/api/resend-verification",
        "/api/password-reset/request",
        "/api/password-reset/confirm",
    }
)


_FORBIDDEN_REGISTRATION_PII_FIELDS = frozenset(
    {
        "date_of_birth",
        "dob",
        "birth_date",
        "birthdate",
        "id_document",
        "identity_document",
        "passport",
        "national_id",
    }
)


_LOG_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
_LOG_ROUTES = (
    _AUTH_PUBLIC_PATHS
    | sync_http.SYNC_PATHS
    | {
        "/",
        "/api/account/data-request",
        "/api/enrich",
        "/api/grade",
        "/api/lemmatize",
        "/api/listening",
        "/api/logout",
        "/api/password",
        "/api/preferences/consent",
        "/api/reading",
        "/api/session",
    }
)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._send(
            200,
            {"ok": True, "message": "Language Guard account server is running."},
        )

    def _client_ip(self) -> str:
        peer = self.client_address[0] if self.client_address else "unknown"
        return _extract_client_ip(peer, self.headers)

    def _enforce_auth_limits(
        self, checks: list[tuple[str, str, int, float]]
    ) -> bool:
        for namespace, subject, max_hits, window_seconds in checks:
            if not subject:
                continue
            allowed, status, msg = _AUTH_ABUSE_GUARD.check_and_record(
                namespace=namespace,
                subject=subject,
                max_hits=max_hits,
                window_seconds=window_seconds,
            )
            if not allowed:
                self._send(status, {"error": msg})
                return False
        return True

    def do_POST(self):
        if self.path in sync_http.SYNC_PATHS:
            try:
                status, body = sync_http.handle_request(
                    self.path, self.headers, self.rfile
                )
            except Exception as error:
                sys.stderr.write("[sync] request failed: %s\n" % type(error).__name__)
                status, body = 500, {"error": "Sync store unavailable."}
            if status == 408:
                self.close_connection = True
            self._send(status, body)
            return

        if self.path == "/api/lemmatize":
            max_body = _LEMMATIZE_MAX_BODY
        elif self.path in _AUTH_PUBLIC_PATHS or self.path in (
            "/api/password",
            "/api/logout",
            "/api/preferences/consent",
            "/api/account/data-request",
        ):
            max_body = _AUTH_MAX_BODY
        else:
            max_body = _MAX_BODY

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send(400, {"error": "Yêu cầu không hợp lệ."})
            return
        if length <= 0 or length > max_body:
            self._send(400, {"error": "Yêu cầu không hợp lệ."})
            return
        try:
            raw_bytes = sync_http._read_bounded(self.rfile, length)
            if len(raw_bytes) != length:
                self._send(400, {"error": "Yêu cầu không hợp lệ."})
                return
            payload = json.loads(raw_bytes.decode("utf-8"))
        except sync_http._BodyTimeout:
            self.close_connection = True
            self._send(408, {"error": "Hết thời gian đọc yêu cầu."})
            return
        except (json.JSONDecodeError, UnicodeError):
            self._send(400, {"error": "Yêu cầu không hợp lệ."})
            return
        if not isinstance(payload, dict):
            self._send(400, {"error": "Yêu cầu không hợp lệ."})
            return

        client_ip = self._client_ip()
        try:
            if self.path == "/api/login":
                self._handle_login(payload, client_ip)
                return
            if self.path == "/api/register":
                self._handle_register(payload, client_ip)
                return
            if self.path == "/api/verify-email":
                self._handle_verify_email(payload, client_ip)
                return
            if self.path == "/api/resend-verification":
                self._handle_resend_verification(payload, client_ip)
                return
            if self.path == "/api/password-reset/request":
                self._handle_password_reset_request(payload, client_ip)
                return
            if self.path == "/api/password-reset/confirm":
                self._handle_password_reset_confirm(payload, client_ip)
                return

            token = _bearer(self.headers.get("Authorization") or "") or str(
                payload.get("token") or ""
            ).strip()
            user = account_store.user_for_token(token)
            if user is None:
                self._send(401, {"error": "Hãy đăng nhập lại."})
                return

            if self.path == "/api/session":
                self._send(200, _public_session_payload(user))
                return
            if self.path == "/api/logout":
                account_store.logout_token(token)
                self._send(200, {"ok": True})
                return
            if self.path == "/api/password":
                if not self._enforce_auth_limits(
                    [("change_pw_uid", str(user["id"]), 10, 15 * 60)]
                ):
                    return
                new_token = account_store.change_password(
                    int(user["id"]),
                    str(payload.get("current_password") or ""),
                    str(payload.get("new_password") or ""),
                )
                self._send(200, {"ok": True, "token": new_token})
                return
            if self.path == "/api/preferences/consent":
                raw_opt = payload.get("research_opt_in")
                if not isinstance(raw_opt, bool):
                    self._send(400, {"error": "research_opt_in must be a boolean."})
                    return
                updated = account_store.set_research_opt_in(int(user["id"]), raw_opt)
                self._send(200, {"ok": True, **updated})
                return
            if self.path == "/api/account/data-request":
                if not self._enforce_auth_limits(
                    [("data_req_uid", str(user["id"]), 5, 24 * 60 * 60)]
                ):
                    return
                req_type = str(payload.get("request_type") or "").strip().lower()
                record = account_store.create_data_request(int(user["id"]), req_type)
                self._send(
                    200,
                    {"ok": True, **record, "contact": _PUBLIC_CONTACT_EMAIL},
                )
                return

            if self.path == "/api/grade":
                # Desktop v1.6.1 session_still_valid() probes POST /api/grade with an empty
                # payload {} to distinguish 401 (expired) from 400 (valid session). Reject
                # empty probes before acquiring AI quota so session checks never burn quota.
                if (
                    not str(payload.get("word") or "").strip()
                    and not str(payload.get("sentence") or "").strip()
                ):
                    self._send(400, {"error": "Cần có từ mục tiêu và câu cần chấm."})
                    return
                self._handle_ai_route(user, "grade", lambda: _grade(payload))
                return
            if self.path == "/api/reading":
                self._handle_ai_route(user, "reading", lambda: _reading(payload))
                return
            if self.path == "/api/listening":
                self._handle_ai_route(
                    user,
                    "listening",
                    lambda: _listening(payload),
                    generic_failure_msg="Không tạo được bài nghe lúc này.",
                )
                return
            if self.path == "/api/enrich":
                self._handle_ai_route(user, "enrich", lambda: _enrich(payload))
                return
            if self.path == "/api/lemmatize":
                self._handle_lemmatize(user, payload)
                return

            self._send(404, {"error": "Không có chức năng này."})
        except account_store.CooldownError as error:
            self._send(
                429,
                {"error": str(error), "retry_after": error.retry_after},
            )
        except account_store.ConfigurationError:
            self._send(
                503,
                {"error": "Account verification service is temporarily unavailable."},
            )
        except (ValueError, ai_teacher.AITeacherError) as error:
            self._send(400, {"error": str(error)})
        except Exception as error:
            sys.stderr.write("[server] request failed: %s\n" % type(error).__name__)
            self._send(500, {"error": "Lỗi máy chủ tạm thời."})

    def _handle_login(self, payload: dict, client_ip: str) -> None:
        ident = str(payload.get("username") or payload.get("email") or "").strip().lower()
        if not self._enforce_auth_limits(
            [
                ("login_ip", client_ip, 40, 15 * 60),
                ("login_id", ident, 25, 15 * 60),
            ]
        ):
            return
        if ident:
            limited, status, msg = _AUTH_ABUSE_GUARD.is_limited(
                namespace="login_fail_id",
                subject=ident,
                max_hits=10,
                window_seconds=15 * 60,
            )
            if limited:
                self._send(status, {"error": msg})
                return
        try:
            token = account_store.login(ident, str(payload.get("password") or ""))
        except ValueError:
            if ident:
                _AUTH_ABUSE_GUARD.check_and_record(
                    namespace="login_fail_id",
                    subject=ident,
                    max_hits=10,
                    window_seconds=15 * 60,
                )
            raise
        user = account_store.user_for_token(token)
        if user is None:
            self._send(500, {"error": "Không xác định được tài khoản sau đăng nhập."})
            return
        # Contract for Desktop v1.6.1 + Web clients: always includes token, user_id, username.
        self._send(200, {"token": token, **_public_session_payload(user)})

    def _handle_register(self, payload: dict, client_ip: str) -> None:
        if not _public_registration_enabled():
            self._send(
                503,
                {"error": "Public registration is currently disabled."},
            )
            return
        raw_email = str(payload.get("email") or "")
        password = str(payload.get("password") or "")
        lang = str(payload.get("lang") or "en").strip().lower()
        raw_opt_in = payload.get("research_opt_in", False)
        if not isinstance(raw_opt_in, bool):
            self._send(400, {"error": "research_opt_in must be a boolean."})
            return

        # Data minimization: refuse unsolicited date-of-birth or identity-document fields.
        if any(str(k).strip().lower() in _FORBIDDEN_REGISTRATION_PII_FIELDS for k in payload):
            self._send(
                400,
                {"error": "Do not submit date of birth or identity documents."},
            )
            return

        # Explicit 18+ eligibility declaration (strict boolean True; fails closed).
        raw_age = payload.get("age_confirmed_18_plus")
        if raw_age is not True:
            self._send(
                400,
                {"error": "You must confirm that you are at least 18 years old to register."},
            )
            return

        # Validate email/password format before consuming rate-limit or email budget.
        norm_email = account_store.normalize_email(raw_email)
        account_store.validate_new_password(password)

        if not self._enforce_auth_limits(
            [
                ("register_ip", client_ip, 5, 60 * 60),
                ("register_email", norm_email, 3, 60 * 60),
            ]
        ):
            return

        sender = _get_email_sender()
        if isinstance(sender, email_sender.DisabledEmailSender):
            self._send(
                503,
                {"error": "Account registration email delivery is not configured yet."},
            )
            return

        # Check email quota BEFORE account lookup so exhausted budget fails uniformly
        # for existing and non-existing emails (no account-existence oracle).
        ok_cap, cap_status, cap_msg = _AUTH_ABUSE_GUARD.check_email_quota("register")
        if not ok_cap:
            self._send(cap_status, {"error": cap_msg})
            return

        tx = account_store.stage_registration(
            norm_email,
            password,
            age_confirmed_18_plus=True,
            research_opt_in=raw_opt_in,
        )
        if tx["status"] == "pending":
            ok_quota, _q_status, _q_msg = _AUTH_ABUSE_GUARD.try_consume_email_quota(
                "register"
            )
            if not ok_quota:
                account_store.abort_registration(tx["tx_id"])
                sys.stderr.write("[email] registration quota exhausted mid-flight\n")
            else:
                msg = email_sender.build_verification_email(
                    norm_email,
                    tx["code"],
                    expires_minutes=account_store.OTP_TTL_SECONDS // 60,
                    lang=lang,
                )
                try:
                    sender.send(msg)
                except email_sender.EmailDeliveryError:
                    account_store.abort_registration(tx["tx_id"])
                    sys.stderr.write("[email] registration delivery failed\n")
                else:
                    account_store.activate_registration(tx["tx_id"])

        # Privacy-preserving response: identical shape whether email was new, already
        # taken, or delivery transiently failed (never exposes account existence).
        self._send(
            200,
            {
                "ok": True,
                "tx_id": tx["tx_id"],
                "expires_in": tx["expires_in"],
                "resend_after": tx["resend_after"],
                "message": "If this email can be registered, a 6-digit verification code has been sent.",
            },
        )

    def _handle_verify_email(self, payload: dict, client_ip: str) -> None:
        if not _public_registration_enabled():
            self._send(
                503,
                {"error": "Public registration is currently disabled."},
            )
            return
        norm_email = account_store.normalize_email(str(payload.get("email") or ""))
        tx_id = str(payload.get("tx_id") or "").strip()
        code = str(payload.get("code") or "").strip()
        if not self._enforce_auth_limits(
            [
                ("verify_ip", client_ip, 15, 15 * 60),
                ("verify_email", norm_email, 10, 15 * 60),
            ]
        ):
            return
        token, user = account_store.verify_registration(norm_email, tx_id, code)
        self._send(200, {"token": token, **_public_session_payload(user)})

    def _handle_resend_verification(self, payload: dict, client_ip: str) -> None:
        if not _public_registration_enabled():
            self._send(
                503,
                {"error": "Public registration is currently disabled."},
            )
            return
        norm_email = account_store.normalize_email(str(payload.get("email") or ""))
        tx_id = str(payload.get("tx_id") or "").strip()
        lang = str(payload.get("lang") or "en").strip().lower()
        if not self._enforce_auth_limits(
            [
                ("resend_ip", client_ip, 5, 60 * 60),
                ("resend_email", norm_email, 3, 60 * 60),
            ]
        ):
            return
        sender = _get_email_sender()
        if isinstance(sender, email_sender.DisabledEmailSender):
            self._send(
                503,
                {"error": "Account registration email delivery is not configured yet."},
            )
            return
        ok_cap, cap_status, cap_msg = _AUTH_ABUSE_GUARD.check_email_quota("register")
        if not ok_cap:
            self._send(cap_status, {"error": cap_msg})
            return
        try:
            res = account_store.prepare_resend_registration_code(norm_email, tx_id)
        except account_store.CooldownError:
            # Enforce actual server-side 60s email cooldown silently (0 emails sent,
            # 0 email quota consumed, prior valid OTP preserved) while returning the
            # exact same privacy-preserving 200 response as dummy, expired, unknown,
            # or consumed transactions so resend never discloses account existence.
            res = {"status": "cooldown_suppressed"}
        if res["status"] == "resent":
            ok_quota, _q_status, _q_msg = _AUTH_ABUSE_GUARD.try_consume_email_quota(
                "register"
            )
            if not ok_quota:
                sys.stderr.write("[email] resend quota exhausted mid-flight\n")
            else:
                msg = email_sender.build_verification_email(
                    norm_email,
                    res["code"],
                    expires_minutes=account_store.OTP_TTL_SECONDS // 60,
                    lang=lang,
                )
                try:
                    sender.send(msg)
                except email_sender.EmailDeliveryError:
                    # Do NOT commit the rotated code: keep the previously delivered OTP usable.
                    sys.stderr.write("[email] resend delivery failed\n")
                else:
                    account_store.commit_resend_registration_code(
                        res["email"],
                        res["tx_id"],
                        res["code_hash"],
                        res["code_salt"],
                        ts=res["ts"],
                    )
        self._send(
            200,
            {
                "ok": True,
                "resend_after": account_store.RESEND_COOLDOWN_SECONDS,
                "message": "If a pending verification exists, a new 6-digit code has been sent.",
            },
        )

    def _handle_password_reset_request(self, payload: dict, client_ip: str) -> None:
        norm_email = account_store.normalize_email(str(payload.get("email") or ""))
        lang = str(payload.get("lang") or "en").strip().lower()
        if not self._enforce_auth_limits(
            [
                ("reset_req_ip", client_ip, 5, 60 * 60),
                ("reset_req_email", norm_email, 3, 60 * 60),
            ]
        ):
            return
        sender = _get_email_sender()
        if isinstance(sender, email_sender.DisabledEmailSender):
            self._send(
                503,
                {"error": "Password reset email delivery is not configured yet."},
            )
            return
        # Check dedicated recovery email quota BEFORE account lookup so exhausted budget
        # fails uniformly for existing and non-existing accounts AND never invalidates
        # a previously usable recovery code.
        ok_cap, cap_status, cap_msg = _AUTH_ABUSE_GUARD.check_email_quota(
            "password_reset"
        )
        if not ok_cap:
            self._send(cap_status, {"error": cap_msg})
            return

        reset_tx = account_store.stage_password_reset(norm_email)
        if reset_tx is not None:
            # Uses dedicated recovery email quota isolated from registration traffic!
            ok_quota, _q_status, _q_msg = _AUTH_ABUSE_GUARD.try_consume_email_quota(
                "password_reset"
            )
            if not ok_quota:
                account_store.abort_password_reset(reset_tx["reset_id"])
                sys.stderr.write("[email] password reset quota exhausted mid-flight\n")
            else:
                msg = email_sender.build_password_reset_email(
                    norm_email,
                    reset_tx["code"],
                    expires_minutes=account_store.OTP_TTL_SECONDS // 60,
                    lang=lang,
                )
                try:
                    sender.send(msg)
                except email_sender.EmailDeliveryError:
                    # Abort staged reset row so any previously delivered recovery code stays valid.
                    account_store.abort_password_reset(reset_tx["reset_id"])
                    sys.stderr.write("[email] password reset delivery failed\n")
                else:
                    account_store.activate_password_reset(
                        reset_tx["reset_id"], now=reset_tx["ts"]
                    )
        self._send(
            200,
            {
                "ok": True,
                "expires_in": account_store.OTP_TTL_SECONDS,
                "message": "If an eligible verified account exists, a 6-digit reset code has been sent.",
            },
        )

    def _handle_password_reset_confirm(self, payload: dict, client_ip: str) -> None:
        norm_email = account_store.normalize_email(str(payload.get("email") or ""))
        code = str(payload.get("code") or "").strip()
        new_password = str(payload.get("new_password") or "")
        if not self._enforce_auth_limits(
            [
                ("reset_confirm_ip", client_ip, 15, 15 * 60),
                ("reset_confirm_email", norm_email, 10, 15 * 60),
            ]
        ):
            return
        account_store.confirm_password_reset(norm_email, code, new_password)
        self._send(200, {"ok": True})

    def _handle_ai_route(
        self,
        user: dict,
        route_name: str,
        fn,
        *,
        generic_failure_msg: str = "",
    ) -> None:
        if not user.get("ai_enabled", True):
            self._send(403, {"error": "Tính năng AI chưa được bật cho tài khoản này."})
            return
        uid = int(user["id"])
        allowed, deny_status, reason = _AI_QUOTA_GUARD.try_acquire(uid, route_name)
        if not allowed:
            self._send(deny_status, {"error": reason})
            return
        try:
            self._send(200, fn())
        except (ValueError, ai_teacher.AITeacherError) as error:
            self._send(400, {"error": str(error)})
        except Exception as error:
            sys.stderr.write(
                "[%s] generation failed: %s\n" % (route_name, type(error).__name__)
            )
            self._send(
                400 if generic_failure_msg else 500,
                {"error": generic_failure_msg or "Không xử lý được yêu cầu AI lúc này."},
            )
        finally:
            _AI_QUOTA_GUARD.release(uid, route_name)

    def _handle_lemmatize(self, user: dict, payload: dict) -> None:
        if not user.get("ai_enabled", True):
            self._send(403, {"error": "Tính năng AI chưa được bật cho tài khoản này."})
            return
        uid = int(user["id"])
        # Check shared AI guard (kill switch + combined global cap + route limits)
        # AND legacy _LEMMATIZE_GUARD (preserves existing test monkeypatching).
        ai_ok, ai_status, ai_reason = _AI_QUOTA_GUARD.try_acquire(uid, "lemmatize")
        if not ai_ok:
            self._send(ai_status, {"error": ai_reason})
            return
        lem_ok = False
        try:
            lem_ok, deny_status, reason = _LEMMATIZE_GUARD.try_acquire(uid)
            if not lem_ok:
                self._send(deny_status, {"error": reason})
                return
            try:
                self._send(200, _lemmatize(payload))
            except ValueError as error:
                self._send(400, {"error": str(error)})
            except Exception as error:
                sys.stderr.write(
                    "[lemmatize] contextual lookup failed: %s\n"
                    % type(error).__name__
                )
                self._send(400, {"error": "Không chuẩn hóa được từ lúc này."})
        finally:
            if lem_ok:
                _LEMMATIZE_GUARD.release(uid)
            _AI_QUOTA_GUARD.release(uid, "lemmatize")

    # The request line, the path and the standard library's error texts are written by the
    # visitor and can hold personal data or credentials. Only values from fixed lists and the
    # numeric status are logged, never those texts, not even shortened or escaped.

    def _log_fields(self, status) -> None:
        method = getattr(self, "command", None)
        # The method is None until a request line was accepted; a path is then not from it.
        route = getattr(self, "path", None) if method else None
        sys.stderr.write(
            "%s - method=%s route=%s status=%s\n"
            % (
                self.address_string(),
                method if method in _LOG_METHODS else "other" if method else "invalid",
                route if route in _LOG_ROUTES else "other" if method else "invalid",
                int(status) if isinstance(status, int) else "-",
            )
        )

    def log_request(self, code="-", size="-"):
        self._log_fields(code)

    def log_error(self, format, *args):
        """An error answer is logged by ``log_request``. Its text repeats the request."""

    def log_message(self, format, *args):
        """Nothing in this server logs free text through the request handler."""

    def _send(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _profile(payload: dict) -> dict:
    code = str(payload.get("language") or "").strip().lower()
    # get() fallback sang ngôn ngữ mặc định nếu mã lạ — giữ hành vi cũ.
    profile = dict(languages.get(code) or {})
    if not profile:
        raise ValueError("Ngôn ngữ không được hỗ trợ.")
    profile["code"] = code
    return profile


def _native_label(payload: dict) -> str:
    return "English" if str(payload.get("native") or "").lower() == "en" else "Tiếng Việt"


def _grade(payload: dict) -> dict:
    return ai_teacher.check_sentence(
        str(payload.get("word") or ""),
        str(payload.get("sentence") or ""),
        str(payload.get("meaning") or ""),
        profile=_profile(payload),
        native_label=_native_label(payload),
        level=str(payload.get("level") or config.READING_LEVEL),
    )


def _reading(payload: dict) -> dict:
    words = payload.get("words") or []
    if not isinstance(words, list) or len(words) > 30:
        raise ValueError("Danh sách từ không hợp lệ.")
    entries = []
    for item in words:
        if isinstance(item, dict):
            entries.append(
                {"word": str(item.get("word") or ""), "vi": str(item.get("vi") or "")}
            )
    return ai_teacher.generate_reading(
        entries,
        level=str(payload.get("level") or config.READING_LEVEL),
        passage_words=int(payload.get("passage_words") or config.READING_PASSAGE_WORDS),
        profile=_profile(payload),
        native_label=_native_label(payload),
    )


_LISTENING_CEFR_LEVELS = frozenset({"A1", "A2", "B1", "B2", "C1", "C2"})


def _listening(payload: dict) -> dict:
    """AI Listening content — validated; canonical meaning wire; no key leak."""
    from listening_content import listening_item_as_dict

    # Strict study-language check — do NOT use languages.get() fallback here.
    code = str(payload.get("language") or "").strip().lower()
    if not code or not languages.is_supported_language(code):
        raise ValueError("Ngôn ngữ không được hỗ trợ.")
    study = languages.get_language(code)
    if study is None:
        raise ValueError("Ngôn ngữ không được hỗ trợ.")
    profile = study.as_profile(include_code=True)

    words = payload.get("words")
    if not isinstance(words, list):
        raise ValueError("Danh sách từ không hợp lệ.")
    if len(words) > int(config.LISTENING_MAX_TARGETS):
        raise ValueError("Quá nhiều từ mục tiêu cho Listening.")
    if len(words) < 1:
        raise ValueError("Cần ít nhất một từ Listening.")
    entries = []
    for item in words:
        if not isinstance(item, dict):
            raise ValueError("Mỗi từ Listening phải là object.")
        raw_word = item.get("word")
        raw_meaning = item.get("meaning")
        if not isinstance(raw_word, str) or not isinstance(raw_meaning, str):
            raise ValueError("word và meaning Listening phải là chuỗi.")
        word = raw_word.strip()
        meaning = raw_meaning.strip()
        if not word or not meaning:
            raise ValueError("Mỗi từ Listening cần word và meaning.")
        if len(word) > 120 or len(meaning) > 240:
            raise ValueError("Từ hoặc nghĩa Listening quá dài.")
        entries.append({"word": word, "meaning": meaning})
    if not entries:
        raise ValueError("Cần ít nhất một từ Listening.")
    native = str(payload.get("native") or "").strip().lower()
    if native not in ("vi", "en"):
        raise ValueError("Ngôn ngữ gốc không hợp lệ.")
    raw_level = payload.get("level", config.READING_LEVEL)
    if not isinstance(raw_level, str):
        raise ValueError("Trình độ CEFR không hợp lệ.")
    level = raw_level.strip().upper()
    if level not in _LISTENING_CEFR_LEVELS:
        raise ValueError("Trình độ CEFR không hợp lệ.")
    item = ai_teacher.generate_listening(
        entries,
        language_code=code,
        native_code=native,
        native_label=_native_label(payload),
        level=level,
        profile=profile,
    )
    return listening_item_as_dict(item)


def _enrich(payload: dict) -> dict:
    """AI vocabulary enrichment — lexical fields only; validated; no vocab write."""
    word = str(payload.get("word") or "").strip()
    meaning = str(payload.get("meaning") or "").strip()
    if not word or not meaning:
        raise ValueError("Cần có từ và nghĩa.")
    if len(word) > 120 or len(meaning) > 240:
        raise ValueError("Từ hoặc nghĩa quá dài.")
    return ai_teacher.enrich_vocabulary(
        word,
        meaning,
        part_of_speech=str(payload.get("part_of_speech") or "").strip(),
        profile=_profile(payload),
        native_label=_native_label(payload),
    )


def _lemmatize(payload: dict) -> dict:
    """AI contextual lemmatization — strictly validated; no fallback language; no vocab write."""
    raw_word = payload.get("word")
    if not isinstance(raw_word, str) or not raw_word.strip():
        raise ValueError("Cần có từ để chuẩn hóa.")
    if "\n" in raw_word or "\r" in raw_word:
        raise ValueError("Từ không hợp lệ.")
    word = " ".join(raw_word.strip().split())
    if len(word) > 120 or not re.search(r"[^\W\d_]", word, re.UNICODE):
        raise ValueError("Từ không hợp lệ.")

    raw_sentence = payload.get("sentence", "")
    if raw_sentence is None:
        raw_sentence = ""
    if not isinstance(raw_sentence, str):
        raise ValueError("Câu ngữ cảnh không hợp lệ.")
    if len(raw_sentence) > 1200:
        raise ValueError("Câu ngữ cảnh quá dài.")
    sentence = " ".join(raw_sentence.strip().split())[:600]

    raw_lang = payload.get("language")
    if not isinstance(raw_lang, str):
        raise ValueError("Ngôn ngữ không được hỗ trợ.")
    code = raw_lang.strip().lower()
    if not code or not languages.is_supported_language(code):
        raise ValueError("Ngôn ngữ không được hỗ trợ.")
    study = languages.get_language(code)
    if study is None:
        raise ValueError("Ngôn ngữ không được hỗ trợ.")
    profile = study.as_profile(include_code=True)

    raw_native = payload.get("native")
    if not isinstance(raw_native, str):
        raise ValueError("Ngôn ngữ gốc không hợp lệ.")
    native = raw_native.strip().lower()
    if native not in ("vi", "en"):
        raise ValueError("Ngôn ngữ gốc không hợp lệ.")
    native_label = "English" if native == "en" else "Tiếng Việt"

    raw_result = ai_teacher.lemmatize_word(
        word,
        sentence=sentence,
        profile=profile,
        native_label=native_label,
    )
    validated = sanitize_lemmatize_ai_payload(raw_result)
    return validated.as_dict()


class _Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # The default prints a traceback, whose last line can quote the request.
        sys.stderr.write("[server] connection failed: %s\n" % type(sys.exc_info()[1]).__name__)


def serve():
    if not config.looks_like_api_key(config.OPENAI_API_KEY):
        print("Can OPENAI_API_KEY trong .env tren may dev. Key khong dua cho nguoi hoc.")
        return 1
    server = _Server((HOST, PORT), Handler)
    print(f"Account server: http://127.0.0.1:{PORT}")
    if HOST in ("127.0.0.1", "localhost", "::1"):
        print("Chi nghe noi bo. Nguoi hoc vao qua HTTPS.")
    else:
        print("Cua so nay giu server chay. Dung go lenh o day.")
        print("Mo mot terminal khac roi chay: python account_server.py add ten_tai_khoan")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    return 0


def _add():
    if len(sys.argv) < 3:
        print("Dung: python account_server.py add ten_tai_khoan")
        return 1
    username = sys.argv[2]
    first = getpass.getpass("Mat khau: ")
    second = getpass.getpass("Nhap lai mat khau: ")
    if first != second:
        print("Hai lan nhap khong giong nhau.")
        return 1
    try:
        account_store.add_user(username, first)
    except ValueError as error:
        print(error)
        return 1
    print(f"Da tao tai khoan {username.strip().lower()}.")
    return 0


def _password():
    if len(sys.argv) < 3:
        print("Dung: python account_server.py password ten_tai_khoan")
        return 1
    username = sys.argv[2]
    first = getpass.getpass("Mat khau moi: ")
    second = getpass.getpass("Nhap lai mat khau moi: ")
    if first != second:
        print("Hai lan nhap khong giong nhau.")
        return 1
    try:
        account_store.set_password(username, first)
    except ValueError as error:
        print(error)
        return 1
    print(f"Da dat mat khau moi cho {username.strip().lower()}.")
    return 0


def _cleanup(arguments: list) -> int:
    """Count expired rows, or delete them with ``--apply``. Prints counts only."""
    if arguments not in ([], ["--apply"]):
        print("Dung: python account_server.py cleanup [--apply]")
        return 2
    apply = bool(arguments)
    try:
        result = account_store.purge_expired_records(apply=apply)
    except Exception as error:
        refusal = {"applied": False, "refused": type(error).__name__}
        if isinstance(error, account_store.CleanupRefusedError):
            refusal.update(database=error.database, reason=error.reason)
        print(json.dumps(refusal))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0 if result["complete"] or (not apply and not result["errors"]) else 1


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if command == "add":
        return _add()
    if command == "password":
        return _password()
    if command == "list":
        for user in account_store.list_users():
            state = "dang mo" if user["active"] else "da khoa"
            print(f"{user['username']}\t{state}\t{user['created_at']}")
        return 0
    if command == "disable":
        if len(sys.argv) < 3:
            print("Dung: python account_server.py disable ten_tai_khoan")
            return 1
        try:
            account_store.set_active(sys.argv[2], False)
        except ValueError as error:
            print(error)
            return 1
        print("Da khoa tai khoan.")
        return 0
    if command == "cleanup":
        return _cleanup(sys.argv[2:])
    if command == "serve":
        return serve()
    print("Lenh: serve, add, password, list, disable, cleanup [--apply]")
    return 1


if __name__ == "__main__":
    sys.exit(main())
