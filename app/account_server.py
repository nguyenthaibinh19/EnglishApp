"""Server tài khoản. API key chỉ đọc từ .env trên máy dev, không gửi cho người học.

Chạy server:
    python account_server.py

Tạo tài khoản (tạm thời chỉ dev tạo, chưa có đăng ký):
    python account_server.py add ten_tai_khoan
    python account_server.py password ten_tai_khoan
    python account_server.py list
    python account_server.py disable ten_tai_khoan
"""

import json
import getpass
import os
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import account_store
import ai_teacher
import config
import languages
import lemmatize_quota
import sync_http
from ai.base import sanitize_lemmatize_ai_payload

# 0.0.0.0 khi chạy trên máy dev. Trên VPS, systemd đặt 127.0.0.1 để chỉ Caddy được vào.
HOST = (os.getenv("ACCOUNT_BIND") or "0.0.0.0").strip() or "0.0.0.0"
PORT = int(os.getenv("ACCOUNT_PORT") or "8765")
_MAX_BODY = 80_000
_LEMMATIZE_MAX_BODY = 8_192

# Backward-compatible alias for tests that instantiate a custom guard.
_LemmatizeUsageGuard = lemmatize_quota.PersistentLemmatizeGuard
_LEMMATIZE_GUARD = lemmatize_quota.build_default_guard()


def _reset_lemmatize_guard(*, clear_db: bool = True) -> None:
    """Test helper to clear /api/lemmatize rate/quota/concurrency state."""
    _LEMMATIZE_GUARD.reset(clear_db=clear_db)


def _bearer(header: str) -> str:
    value = (header or "").strip()
    if value.lower().startswith("bearer "):
        return value[7:].strip()
    return ""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._send(200, {"ok": True, "message": "Language Guard account server is running."})

    def do_POST(self):
        if self.path in sync_http.SYNC_PATHS:
            try:
                status, body = sync_http.handle_request(self.path, self.headers, self.rfile)
            except Exception as error:
                sys.stderr.write("[sync] request failed: %s\n" % type(error).__name__)
                status, body = 500, {"error": "Sync store unavailable."}
            if status == 408:
                self.close_connection = True
            self._send(status, body)
            return
        max_body = _LEMMATIZE_MAX_BODY if self.path == "/api/lemmatize" else _MAX_BODY
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send(400, {"error": "Yêu cầu không hợp lệ."})
            return
        if length <= 0 or length > max_body:
            self._send(400, {"error": "Yêu cầu không hợp lệ."})
            return
        try:
            if self.path == "/api/lemmatize":
                raw_bytes = sync_http._read_bounded(self.rfile, length)
                if len(raw_bytes) != length:
                    self._send(400, {"error": "Yêu cầu không hợp lệ."})
                    return
                payload = json.loads(raw_bytes.decode("utf-8"))
            else:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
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
        try:
            if self.path == "/api/login":
                # Contract for Account UX / RC clients: token + stable server user_id.
                # Older clients that only read ``token`` remain compatible. Never omit
                # user_id for a successful login — that surfaces as a desktop error.
                token = account_store.login(
                    str(payload.get("username") or ""),
                    str(payload.get("password") or ""),
                )
                user = account_store.user_for_token(token)
                if user is None:
                    self._send(
                        500,
                        {"error": "Không xác định được tài khoản sau đăng nhập."},
                    )
                    return
                self._send(
                    200,
                    {
                        "token": token,
                        "user_id": int(user["id"]),
                        "username": user["username"],
                    },
                )
                return
            token = _bearer(self.headers.get("Authorization") or "") or str(payload.get("token") or "").strip()
            user = account_store.user_for_token(token)
            if user is None:
                self._send(401, {"error": "Hãy đăng nhập lại."})
                return
            if self.path == "/api/session":
                self._send(
                    200,
                    {"user_id": int(user["id"]), "username": user["username"]},
                )
                return
            if self.path == "/api/grade":
                self._send(200, _grade(payload))
                return
            if self.path == "/api/reading":
                self._send(200, _reading(payload))
                return
            if self.path == "/api/listening":
                try:
                    self._send(200, _listening(payload))
                except ValueError as error:
                    # Validation messages are safe (our own Vietnamese strings).
                    self._send(400, {"error": str(error)})
                except Exception as error:
                    # Never forward provider/SDK/prompt details to the desktop.
                    sys.stderr.write(
                        "[listening] generation failed: %s\n" % type(error).__name__
                    )
                    self._send(
                        400,
                        {"error": "Không tạo được bài nghe lúc này."},
                    )
                return
            if self.path == "/api/enrich":
                self._send(200, _enrich(payload))
                return
            if self.path == "/api/lemmatize":
                uid = int(user["id"])
                allowed, deny_status, reason = _LEMMATIZE_GUARD.try_acquire(uid)
                if not allowed:
                    self._send(deny_status, {"error": reason})
                    return
                try:
                    self._send(200, _lemmatize(payload))
                except ValueError as error:
                    self._send(400, {"error": str(error)})
                except Exception as error:
                    sys.stderr.write(
                        "[lemmatize] contextual lookup failed: %s\n" % type(error).__name__
                    )
                    self._send(400, {"error": "Không chuẩn hóa được từ lúc này."})
                finally:
                    _LEMMATIZE_GUARD.release(uid)
                return
            self._send(404, {"error": "Không có chức năng này."})
        except (ValueError, ai_teacher.AITeacherError) as error:
            self._send(400, {"error": str(error)})
        except Exception as error:
            self._send(500, {"error": f"Lỗi máy chủ: {error}"})

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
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
            entries.append({"word": str(item.get("word") or ""), "vi": str(item.get("vi") or "")})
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
    # Authoritative Phase 17C maximum — not env-overridable past LISTENING_MAX_TARGETS.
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

    # Strict study-language check — NEVER use _profile()/languages.get() fallback here.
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

    # Strict native-language check (only vi | en supported).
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
    # Re-validate provider payload so malformed AI output never reaches the client.
    validated = sanitize_lemmatize_ai_payload(raw_result)
    return validated.as_dict()


def serve():
    if not config.looks_like_api_key(config.OPENAI_API_KEY):
        print("Can OPENAI_API_KEY trong .env tren may dev. Key khong dua cho nguoi hoc.")
        return 1
    server = ThreadingHTTPServer((HOST, PORT), Handler)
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
    if command == "serve":
        return serve()
    print("Lenh: serve, add, password, list, disable")
    return 1


if __name__ == "__main__":
    sys.exit(main())
