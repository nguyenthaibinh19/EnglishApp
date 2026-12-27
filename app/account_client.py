"""Máy người học gọi server tài khoản. Không bao giờ nhận API key."""

import json
import urllib.error
import urllib.request

import config


class AccountError(RuntimeError):
    pass


class SessionExpired(AccountError):
    """Token còn lưu trên máy nhưng server không nhận."""


def _post(path: str, payload: dict, token: str = "", timeout: float = None) -> dict:
    import app_environment

    # Phase 20.1–20.3 trial boundaries: candidate / isolated RC / 20d3 network-refused.
    try:
        from learning_runtime import refuse_trial_network_access

        refuse_trial_network_access(action=f"account request {path}")
    except RuntimeError as error:
        raise AccountError(str(error)) from error

    base = config.ACCOUNT_SERVER_URL.rstrip("/")
    # Authenticated calls fail closed on identity / production-host misuse.
    # Login without a token still validates the backend host for non-production.
    try:
        app_environment.assert_network_writes_allowed(base)
    except app_environment.EnvironmentIdentityError as error:
        raise AccountError(str(error)) from error
    url = base + path
    body = dict(payload)
    if token:
        body["token"] = token
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST")
    request.add_header("Content-Type", "application/json")
    request.add_header("User-Agent", "LanguageGuard")
    if token:
        request.add_header("Authorization", "Bearer " + token)
    try:
        # Never follow redirects — credentials must not leave the first hop (ADR-025 F2).
        with app_environment.open_without_redirects(
            request, timeout=timeout or config.OPENAI_TIMEOUT
        ) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code in {301, 302, 303, 307, 308}:
            location = error.headers.get("Location") or ""
            try:
                app_environment.assert_redirect_allowed(location)
            except app_environment.EnvironmentIdentityError as redirect_error:
                raise AccountError(str(redirect_error)) from redirect_error
            raise AccountError("Account server redirect refused.") from error
        detail = error.read().decode("utf-8", errors="replace")
        try:
            message = json.loads(detail).get("error") or detail
        except json.JSONDecodeError:
            message = detail or str(error)
        if error.code == 401:
            # A late answer about an old session must not sign out the one in use now.
            if token == config.account_token():
                config.clear_account()
            raise SessionExpired(str(message)) from error
        raise AccountError(str(message)) from error
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as error:
        raise AccountError(
            config.ui(
                "Không kết nối được. Hãy kiểm tra mạng rồi thử lại.",
                "Could not connect. Check your internet and try again.",
            )
        ) from error
    if not isinstance(body, dict):
        raise AccountError("Máy chủ trả về dữ liệu lạ.")
    if body.get("error"):
        raise AccountError(str(body["error"]))
    return body


def session_still_valid() -> bool:
    """True nếu phiên còn dùng được hoặc server không trả lời.

    Token hết hạn thì xóa, để app hỏi đăng nhập lại thay vì kẹt ở thông báo lỗi.
    """
    if not config.account_token():
        return False
    try:
        _post("/api/grade", {}, config.account_token(), timeout=8)
    except SessionExpired:
        return False
    except AccountError:
        return True
    return True


def login(username: str, password: str) -> str:
    body = _post("/api/login", {"username": username, "password": password}, timeout=20)
    token = str(body.get("token") or "")
    if not token:
        raise AccountError("Máy chủ không cấp phiên đăng nhập.")
    return token


def login_session(username: str, password: str) -> tuple:
    """Return ``(token, user_id)`` for account-local sync bootstrap.

    ``user_id`` must be the server-issued integer from ``/api/login`` (or, when
    the login body is an older token-only shape, from ``/api/session``). The
    client never invents or derives it from the username.
    """
    body = _post("/api/login", {"username": username, "password": password}, timeout=20)
    token = str(body.get("token") or "")
    if not token:
        raise AccountError("Máy chủ không cấp phiên đăng nhập.")
    try:
        user_id = int(body.get("user_id") or 0)
    except (TypeError, ValueError):
        user_id = 0
    if user_id < 1:
        # Compatibility path for a server that issues a token but still omits
        # user_id on /api/login while already exposing /api/session.
        try:
            session = _post("/api/session", {}, token, timeout=8)
            user_id = int(session.get("user_id") or 0)
        except (AccountError, TypeError, ValueError):
            user_id = 0
    if user_id < 1:
        raise AccountError("Máy chủ không trả về user_id.")
    return token, user_id


def session_user() -> dict:
    """Return ``{user_id, username}`` for the saved Bearer session."""
    return _post("/api/session", {}, config.account_token(), timeout=8)


def grade_sentence(word: str, sentence: str, meaning: str) -> dict:
    profile = config.current_language()
    return _post(
        "/api/grade",
        {
            "word": word,
            "sentence": sentence,
            "meaning": meaning,
            "language": profile["code"],
            "native": config.native_code(),
            "level": config.READING_LEVEL,
        },
        config.account_token(),
    )


def generate_reading(entries: list) -> dict:
    profile = config.current_language()
    from vocabulary_model import wire_meaning_as_vi

    words = wire_meaning_as_vi(entries)
    return _post(
        "/api/reading",
        {
            "words": words,
            "language": profile["code"],
            "native": config.native_code(),
            "level": config.READING_LEVEL,
            "passage_words": config.READING_PASSAGE_WORDS,
        },
        config.account_token(),
    )


def generate_listening(
    entries: list,
    *,
    language_code: str = None,
    native_language: str = None,
    level: str = None,
) -> dict:
    """Request AI Listening content via account server. Never receives an API key.

    Wire uses canonical ``meaning`` (not legacy ``vi``).
    """
    profile = config.current_language()
    code = str(language_code or profile["code"]).strip().lower()
    native = str(native_language or config.native_code()).strip().lower()
    words = []
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        from text_utils import entry_word, strip_tags
        from vocabulary_model import entry_meaning

        word = strip_tags(entry_word(entry)).strip()
        meaning = str(entry_meaning(entry) or "").strip()
        if word and meaning:
            words.append({"word": word, "meaning": meaning})
    return _post(
        "/api/listening",
        {
            "words": words,
            "language": code,
            "native": native,
            "level": str(level or config.READING_LEVEL).strip().upper(),
        },
        config.account_token(),
    )


def enrich_vocabulary(
    word: str,
    meaning: str,
    part_of_speech: str = "",
    language_code: str = None,
    native_language: str = None,
) -> dict:
    """Request AI enrichment draft via account server. Never receives an API key."""
    profile = config.current_language()
    return _post(
        "/api/enrich",
        {
            "word": word,
            "meaning": meaning,
            "part_of_speech": part_of_speech or "",
            "language": language_code or profile["code"],
            "native": native_language or config.native_code(),
        },
        config.account_token(),
    )


def lemmatize_word(
    word: str,
    sentence: str = "",
    *,
    language_code: str = None,
    native_language: str = None,
    token: str = None,
    auth_revalidator=None,
) -> dict:
    """Request contextual lemma / citation form via account server. Never receives an API key.

    When ``auth_revalidator`` is supplied, it is invoked immediately before HTTP
    dispatch so stale or switched account sessions are refused without sending
    another account's credentials.
    """
    if callable(auth_revalidator):
        try:
            auth_revalidator()
        except AccountError:
            raise
        except Exception as error:
            raise AccountError(str(error)) from error
    profile = config.current_language()
    auth_token = config.account_token() if token is None else str(token or "")
    if token is not None and not auth_token:
        raise AccountError("Phiên đăng nhập đã thay đổi hoặc đã đăng xuất.")
    return _post(
        "/api/lemmatize",
        {
            "word": str(word or "").strip(),
            "sentence": str(sentence or "").strip()[:600],
            "language": language_code if language_code is not None else profile["code"],
            "native": native_language if native_language is not None else config.native_code(),
        },
        auth_token,
    )
