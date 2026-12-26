"""Từ điển theo từng cặp ngôn ngữ. Không tải sẵn mọi tiếng.

Tiếng Anh: một file SQLite WikDict (CC BY-SA) cho đúng ngôn ngữ đang học.
Tiếng Việt: WikDict không có bản Việt, nên tra trực tuyến rồi lưu kết quả
trên máy. Lần sau cùng một từ không cần gọi mạng nữa.

Tra trực tuyến (MyMemory) cần hai điều kiện: ``ONLINE_LOOKUP_ENABLED`` và người học
đã cho phép (``online_translation``). App không tự tra trực tuyến khi không ai bấm nút.
"""

import json
import os
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request

import languages
import online_translation
from text_utils import fold_accents, normalize, without_article, without_elision

WIKIDICT_VERSION = "2_2026-06"
_USER_AGENT = "LanguageGuard/1.0"

# May the app use MyMemory at all? The Owner decided on 2026-12-26 that it may, for learners
# who have allowed it. That is about operation only: the legal assessment (decision D3) is
# still pending. False stops every request, whatever the learner has allowed. This is a
# source constant on purpose: no setting, environment variable or account can change it.
ONLINE_LOOKUP_ENABLED = True

_sending = set()  # online lookups on their way, so a second click does not send again
_sending_lock = threading.Lock()

# Đuôi hay gặp khi từ trong bài đã bị chia. Tra dạng gốc nếu dạng đủ không có.
_SUFFIXES = {
    "nl": ("en", "e", "s", "t"),
    "en": ("ing", "es", "ed", "er", "s"),
    "fr": ("ent", "es", "e", "s"),
    "de": ("en", "er", "e", "n", "s"),
    "es": ("es", "s"),
    "it": ("es", "i", "e", "o", "a"),
    "pt": ("es", "s"),
}


class DictionaryError(Exception):
    pass


class OnlineLookupUnavailable(DictionaryError):
    """Not saved on this computer, and MyMemory is switched off for everybody."""


class OnlineLookupNeedsPermission(DictionaryError):
    """Not saved on this computer, and this learner has not allowed online lookups."""


class OnlineLookupOutdated(DictionaryError):
    """Another person or another sign-in is in use than when the button was pressed."""


class OnlineLookupBusy(DictionaryError):
    """The same text is already on its way."""


def _msg(vi: str, en: str) -> str:
    import config

    return config.ui(vi, en)


def dict_dir() -> str:
    import config

    path = os.path.join(config.data_dir(), "dicts")
    os.makedirs(path, exist_ok=True)
    return path


def pack_path(source: str, native: str) -> str:
    if native == "en":
        return os.path.join(dict_dir(), f"{source}-en.sqlite3")
    return os.path.join(dict_dir(), f"{source}-vi.sqlite")


def probe_word(source: str) -> str:
    lang = languages.resolve_language(source)
    text = normalize(lang.sample or "")
    text = without_elision(without_article(text, lang.articles), lang.elisions)
    return text.split(" ")[0] if text else ""


def lookup_keys(word: str, source: str) -> list:
    """Các dạng để tra: nguyên từ, bỏ mạo từ, bỏ dấu, rồi mới đến dạng gốc."""
    lang = languages.resolve_language(source)
    articles = lang.articles or ()
    elisions = lang.elisions or ()
    forms = []

    def add(value: str):
        value = normalize(value)
        if len(value) < 2 or value in articles:
            return
        if value not in forms:
            forms.append(value)
        folded = fold_accents(value)
        if folded not in forms:
            forms.append(folded)

    base = normalize(word)
    add(base)
    add(without_article(base, articles))
    add(without_elision(base, elisions))
    bare = without_elision(without_article(base, articles), elisions)
    add(bare)

    for form in list(forms):
        for suffix in _SUFFIXES.get(source, ()):
            if form.endswith(suffix) and len(form) - len(suffix) >= 3:
                add(form[: -len(suffix)])
    try:
        import lemmatizer

        for cand in lemmatizer.lemma_lookup_keys(base, source):
            add(cand)
    except Exception:
        pass
    return forms


def has_headword(word: str, source: str) -> bool:
    """Fast offline check whether ``word`` exists as a headword in local dict packs.

    Never makes network requests. Checks the downloaded WikDict SQLite
    (``{source}-en.sqlite3``) and cached ``{source}-vi.sqlite`` when present.
    Checks exact stripped casing first (preserving German noun headwords like
    ``Gebiet``) and falls back to normalized lowercase using indexed ``=`` lookups.
    """
    raw = str(word or "").strip()
    key = normalize(raw)
    if len(key) < 2 or not source:
        return False
    probe_keys = [raw, key] if raw and raw != key else [key]
    en_path = pack_path(source, "en")
    if os.path.isfile(en_path):
        connection = None
        try:
            connection = sqlite3.connect(en_path)
            for probe in probe_keys:
                row = connection.execute(
                    "SELECT 1 FROM simple_translation WHERE written_rep = ? LIMIT 1",
                    (probe,),
                ).fetchone()
                if row is not None:
                    return True
        except sqlite3.Error:
            pass
        finally:
            if connection is not None:
                connection.close()
    vi_path = pack_path(source, "vi")
    if os.path.isfile(vi_path):
        connection = None
        try:
            connection = sqlite3.connect(vi_path)
            for probe in probe_keys:
                row = connection.execute(
                    "SELECT 1 FROM gloss WHERE word = ? LIMIT 1",
                    (probe,),
                ).fetchone()
                if row is not None:
                    return True
        except sqlite3.Error:
            pass
        finally:
            if connection is not None:
                connection.close()
    return False


def _direct_lookup_keys(word: str, source: str, *, extra_keys: list = None) -> list:
    """Direct headword lookup keys without speculative suffix stripping."""
    lang = languages.resolve_language(source)
    articles = lang.articles or ()
    elisions = lang.elisions or ()
    keys: list[str] = []

    def add_exact(value: str):
        v = str(value or "").strip()
        if len(normalize(v)) < 2 or normalize(v) in articles:
            return
        if v not in keys:
            keys.append(v)

    def add_norm(value: str):
        nv = normalize(value)
        if len(nv) < 2 or nv in articles:
            return
        if nv not in keys:
            keys.append(nv)
        folded = fold_accents(nv)
        if folded not in keys:
            keys.append(folded)

    for k in extra_keys or []:
        add_exact(k)
        add_norm(k)
    raw = str(word or "").strip()
    add_exact(raw)
    base = normalize(raw)
    add_norm(base)
    add_norm(without_article(base, articles))
    add_norm(without_elision(base, elisions))
    add_norm(without_elision(without_article(base, articles), elisions))
    return keys


def lookup_wikdict_with_headword(
    path: str, word: str, source: str, *, extra_keys: list = None
) -> tuple[str, list]:
    """Return ``(matched_headword, glosses)`` conservatively from WikDict SQLite.

    Preserves F1 conservative semantics:
    1. Checks direct/article-stripped headword keys first (no suffix guessing).
    2. Only if no direct hit exists, consults ``lemmatizer.resolve_lemma`` with
       this SQLite DB as the headword oracle. Ambiguous multi-candidate words
       (e.g. Dutch ``paarden`` when both ``paard`` and ``paren`` exist) retain
       the surface form and return ``("", [])`` instead of arbitrarily picking
       one candidate.
    """
    if not path or not os.path.isfile(path):
        return "", []
    direct_keys = _direct_lookup_keys(word, source, extra_keys=extra_keys)
    if not direct_keys:
        return "", []
    try:
        connection = sqlite3.connect(path)
    except sqlite3.Error as error:
        raise DictionaryError(_msg(f"Không mở được từ điển: {error}", f"Couldn't open the dictionary: {error}")) from error
    try:
        def _query_key(key: str) -> list:
            rows = connection.execute(
                "SELECT trans_list FROM simple_translation WHERE written_rep = ? "
                "ORDER BY max_score DESC LIMIT 4",
                (key,),
            ).fetchall()
            glosses = []
            for (trans_list,) in rows:
                for gloss in split_glosses(trans_list):
                    if gloss not in glosses:
                        glosses.append(gloss)
            return glosses[:6]

        for key in direct_keys:
            glosses = _query_key(key)
            if glosses:
                return key, glosses

        # Conservative morphological/irregular fallback via lemmatizer oracle.
        try:
            import lemmatizer

            def _db_has_headword(cand: str, _lang: str) -> bool:
                raw_c = str(cand or "").strip()
                norm_c = normalize(raw_c)
                probes = [raw_c, norm_c] if raw_c and raw_c != norm_c else [norm_c]
                for p in probes:
                    if p and connection.execute(
                        "SELECT 1 FROM simple_translation WHERE written_rep = ? LIMIT 1",
                        (p,),
                    ).fetchone() is not None:
                        return True
                return False

            resolved = lemmatizer.resolve_lemma(
                word, source, headword_exists=_db_has_headword
            )
            if resolved.changed and resolved.lemma:
                for key in _direct_lookup_keys(resolved.lemma, source):
                    glosses = _query_key(key)
                    if glosses:
                        return key, glosses
        except Exception:
            pass
    except sqlite3.Error as error:
        raise DictionaryError(_msg(f"Không tra được từ điển: {error}", f"Couldn't look up the dictionary: {error}")) from error
    finally:
        connection.close()
    return "", []


def lookup_with_headword(
    word: str, source: str, native: str, *, extra_keys: list = None, permit=None
) -> tuple[str, list]:
    """Conservative ``lookup()`` returning ``(matched_headword, glosses)``."""
    if not word or source == native:
        return "", []
    if native == "en":
        path = pack_path(source, "en")
        if not os.path.isfile(path):
            raise DictionaryError(_msg(
                "Chưa tải từ điển tiếng Anh cho ngôn ngữ này.",
                "The English dictionary for this language is not downloaded yet.",
            ))
        return lookup_wikdict_with_headword(path, word, source, extra_keys=extra_keys)
    if native != "vi":
        return "", []
    direct_keys = _direct_lookup_keys(word, source, extra_keys=extra_keys)
    if not direct_keys:
        return "", []
    path = pack_path(source, "vi")
    if os.path.isfile(path):
        connection = None
        try:
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE IF NOT EXISTS gloss(word TEXT PRIMARY KEY, gloss TEXT)")

            def _query_vi(key: str) -> list:
                row = connection.execute(
                    "SELECT gloss FROM gloss WHERE word = ?", (key,)
                ).fetchone()
                return split_glosses(row[0])[:6] if row and row[0] else []

            for key in direct_keys:
                glosses = _query_vi(key)
                if glosses:
                    return key, glosses

            try:
                import lemmatizer

                def _vi_has_headword(cand: str, _lang: str) -> bool:
                    raw_c = str(cand or "").strip()
                    norm_c = normalize(raw_c)
                    probes = [raw_c, norm_c] if raw_c and raw_c != norm_c else [norm_c]
                    for p in probes:
                        if p and connection.execute(
                            "SELECT 1 FROM gloss WHERE word = ? LIMIT 1",
                            (p,),
                        ).fetchone() is not None:
                            return True
                    return False

                resolved = lemmatizer.resolve_lemma(
                    word, source, headword_exists=_vi_has_headword
                )
                if resolved.changed and resolved.lemma:
                    for key in _direct_lookup_keys(resolved.lemma, source):
                        glosses = _query_vi(key)
                        if glosses:
                            return key, glosses
            except Exception:
                pass
        except sqlite3.Error as error:
            raise DictionaryError(_msg(
                f"Không đọc được từ điển đã lưu: {error}",
                f"Couldn't read the saved dictionary: {error}",
            )) from error
        finally:
            if connection is not None:
                connection.close()
    cloud_key = normalize(direct_keys[0])
    glosses = _cloud_glosses(
        cloud_key, source, "vi", permit, lambda found: _store_cache(source, cloud_key, found)
    )
    return (cloud_key, glosses) if glosses else ("", [])


def split_glosses(text: str) -> list:
    glosses = []
    for piece in str(text or "").split("|"):
        item = piece.strip()
        if item and item not in glosses:
            glosses.append(item)
    return glosses


def lookup_wikdict(path: str, word: str, source: str) -> list:
    if not path or not os.path.isfile(path):
        return []
    keys = lookup_keys(word, source)
    if not keys:
        return []
    try:
        connection = sqlite3.connect(path)
    except sqlite3.Error as error:
        raise DictionaryError(_msg(f"Không mở được từ điển: {error}", f"Couldn't open the dictionary: {error}")) from error
    try:
        for key in keys:
            rows = connection.execute(
                "SELECT trans_list FROM simple_translation WHERE written_rep = ? "
                "ORDER BY max_score DESC LIMIT 4",
                (key,),
            ).fetchall()
            glosses = []
            for (trans_list,) in rows:
                for gloss in split_glosses(trans_list):
                    if gloss not in glosses:
                        glosses.append(gloss)
            if glosses:
                return glosses[:6]
    except sqlite3.Error as error:
        raise DictionaryError(_msg(f"Không tra được từ điển: {error}", f"Couldn't look up the dictionary: {error}")) from error
    finally:
        connection.close()
    return []


def is_ready(source: str, native: str) -> bool:
    if source == native:
        return True
    if native == "vi":
        return True  # there is no Vietnamese file to download
    path = pack_path(source, native)
    if not os.path.isfile(path):
        return False
    word = probe_word(source)
    if not word:
        return False
    try:
        return bool(lookup_wikdict(path, word, source))
    except DictionaryError:
        return False


def install(source: str, native: str, on_progress=None):
    """Tải hoặc kiểm tra gói của một ngôn ngữ. on_progress nhận số từ 0 đến 1."""
    report = on_progress or (lambda _fraction: None)
    if source == native:
        report(1)
        return
    if native == "en":
        _install_wikdict(source, report)
        return
    if native == "vi":
        report(1)  # nothing to download, and no sample word is looked up
        return
    raise DictionaryError(_msg(
        "Chỉ dịch được sang tiếng Việt hoặc tiếng Anh.",
        "Translation only works into Vietnamese or English.",
    ))


def remove_pack(source: str, native: str):
    path = pack_path(source, native)
    for candidate in (path, path + ".part"):
        if os.path.isfile(candidate):
            try:
                os.remove(candidate)
            except OSError:
                pass


def remove_language(source: str):
    """Xóa mọi gói từ điển của một ngôn ngữ, cả bản tiếng Anh và bản tiếng Việt."""
    for native in ("en", "vi"):
        remove_pack(source, native)
        phrase = _phrase_path(source, native)
        if os.path.isfile(phrase):
            try:
                os.remove(phrase)
            except OSError:
                pass


def translate_sentence(text: str, source: str, native: str, *, permit=None) -> str:
    """Dịch một câu sang ngôn ngữ gốc. Kết quả được lưu để lần sau không gọi mạng."""
    cleaned = " ".join((text or "").split())
    if len(cleaned) < 2 or source == native:
        return ""
    cached = _phrase_get(source, native, cleaned)
    if cached:
        return cached
    glosses = _cloud_glosses(
        cleaned,
        source,
        native,
        permit,
        lambda found: _phrase_put(source, native, cleaned, found[0]),
    )
    return glosses[0] if glosses else ""


def _phrase_path(source: str, native: str) -> str:
    return os.path.join(dict_dir(), f"{source}-{native}.phrases.sqlite")


def _phrase_get(source: str, native: str, text: str) -> str:
    path = _phrase_path(source, native)
    if not os.path.isfile(path):
        return ""
    connection = sqlite3.connect(path)
    try:
        connection.execute("CREATE TABLE IF NOT EXISTS phrase(text TEXT PRIMARY KEY, gloss TEXT)")
        row = connection.execute("SELECT gloss FROM phrase WHERE text = ?", (text,)).fetchone()
    finally:
        connection.close()
    return (row[0] if row else "") or ""


def _phrase_put(source: str, native: str, text: str, gloss: str):
    path = _phrase_path(source, native)
    connection = sqlite3.connect(path)
    try:
        connection.execute("CREATE TABLE IF NOT EXISTS phrase(text TEXT PRIMARY KEY, gloss TEXT)")
        connection.execute(
            "INSERT OR REPLACE INTO phrase(text, gloss) VALUES (?, ?)",
            (text, gloss),
        )
        connection.commit()
    finally:
        connection.close()


def learner_gloss(word: str, source: str = None) -> str:
    """Nghĩa để hiện cho người học, theo ngôn ngữ gốc đang chọn."""
    import config

    source = source or config.active_code()
    native = config.native_code()
    if not word or source == native:
        return ""
    try:
        glosses = lookup(word, source, native)
    except DictionaryError:
        return ""
    return glosses[0] if glosses else ""


def lookup(word: str, source: str, native: str, *, permit=None) -> list:
    """Tra một từ. Tiếng Anh đọc file đã tải. Tiếng Việt dùng bản lưu, thiếu thì gọi mạng.

    Chỉ gọi mạng khi có ``permit`` lấy từ ``online_translation.permit()`` lúc người học bấm.
    """
    if not word or source == native:
        return []
    keys = lookup_keys(word, source)
    if not keys:
        return []
    if native == "en":
        path = pack_path(source, "en")
        if not os.path.isfile(path):
            raise DictionaryError(_msg(
                "Chưa tải từ điển tiếng Anh cho ngôn ngữ này.",
                "The English dictionary for this language is not downloaded yet.",
            ))
        return lookup_wikdict(path, word, source)
    if native != "vi":
        return []

    path = pack_path(source, "vi")
    cached = _cached_glosses(path, keys)
    if cached:
        return cached
    return _cloud_glosses(
        keys[0], source, "vi", permit, lambda found: _store_cache(source, keys[0], found)
    )


def _install_wikdict(source: str, report):
    url = (
        "https://download.wikdict.com/dictionaries/sqlite/"
        f"{WIKIDICT_VERSION}/{source}-en.sqlite3"
    )
    destination = pack_path(source, "en")
    temporary = destination + ".part"
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            total = int(response.headers.get("Content-Length") or 0)
            received = 0
            with open(temporary, "wb") as handle:
                while True:
                    chunk = response.read(64 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    received += len(chunk)
                    if total:
                        report(min(received / total, 0.9))
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        _discard(temporary)
        raise DictionaryError(_msg(f"Không tải được từ điển: {error}", f"Couldn't download the dictionary: {error}")) from error

    report(0.92)
    try:
        _index_wikdict(temporary)
        word = probe_word(source)
        if word and not lookup_wikdict(temporary, word, source):
            raise DictionaryError(_msg(
                f"Từ điển đã tải nhưng không tra được từ mẫu “{word}”.",
                f"The dictionary downloaded, but the sample word “{word}” was not found.",
            ))
    except DictionaryError:
        _discard(temporary)
        raise
    except sqlite3.Error as error:
        _discard(temporary)
        raise DictionaryError(_msg(f"File từ điển bị lỗi: {error}", f"The dictionary file is damaged: {error}")) from error

    os.replace(temporary, destination)
    report(1)


def _index_wikdict(path: str):
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_simple_rep ON simple_translation(written_rep)"
        )
        connection.commit()
    finally:
        connection.close()


def _cached_glosses(path: str, keys: list) -> list:
    if not path or not os.path.isfile(path) or not keys:
        return []
    connection = None
    try:
        connection = sqlite3.connect(path)
        connection.execute("CREATE TABLE IF NOT EXISTS gloss(word TEXT PRIMARY KEY, gloss TEXT)")
        for key in keys:
            row = connection.execute(
                "SELECT gloss FROM gloss WHERE word = ?", (key,)
            ).fetchone()
            if row and row[0]:
                return split_glosses(row[0])[:6]
    except sqlite3.Error as error:
        raise DictionaryError(_msg(
            f"Không đọc được từ điển đã lưu: {error}",
            f"Couldn't read the saved dictionary: {error}",
        )) from error
    finally:
        if connection is not None:
            connection.close()
    return []


def _store_cache(source: str, word: str, glosses: list):
    path = pack_path(source, "vi")
    connection = sqlite3.connect(path)
    try:
        connection.execute("CREATE TABLE IF NOT EXISTS gloss(word TEXT PRIMARY KEY, gloss TEXT)")
        connection.execute(
            "INSERT OR REPLACE INTO gloss(word, gloss) VALUES (?, ?)",
            (normalize(word), " | ".join(glosses)),
        )
        connection.commit()
    finally:
        connection.close()


def permission_error(asked_by) -> DictionaryError:
    """Why a lookup of ``asked_by`` (an ``online_translation.Context``) may not go on."""
    if asked_by is not None and asked_by != online_translation.context():
        return OnlineLookupOutdated(_msg(
            "Tài khoản đang dùng đã thay đổi, nên app đã dừng lần dịch này. Hãy bấm lại.",
            "The account in use has changed, so the app stopped this translation. "
            "Please press the button again.",
        ))
    return OnlineLookupNeedsPermission(_msg(
        "Không có sẵn trên máy này, và dịch trực tuyến đang tắt. Bạn có thể bật trong "
        "Cài đặt, hoặc tự gõ nghĩa của từ.",
        "Not saved on this computer, and online translation is off. You can turn it on in "
        "Settings, or type the meaning of the word yourself.",
    ))


def _cloud_glosses(word: str, source: str, native: str, permit, save) -> list:
    """The only place that contacts MyMemory. Both conditions come before the URL exists.

    ``save`` keeps a found answer on this computer. It runs only while the permit holds.
    """
    asked_by = permit.context if permit is not None else None
    if not ONLINE_LOOKUP_ENABLED:
        raise OnlineLookupUnavailable(_msg(
            "Không có sẵn trên máy này, và dịch trực tuyến tạm thời chưa dùng được. "
            "Bạn có thể tự gõ nghĩa của từ.",
            "Not saved on this computer, and online translation is temporarily unavailable. "
            "You can type the meaning of the word yourself.",
        ))
    key = (word, source, native)
    with _sending_lock:
        if key in _sending:
            raise OnlineLookupBusy(_msg("Đang dịch, bạn chờ một chút.", "Still translating."))
        _sending.add(key)
    try:
        if not online_translation.is_valid(permit):
            raise permission_error(asked_by)
        permit.used = True
        glosses = _ask_mymemory(word, source, native)
    finally:
        with _sending_lock:
            _sending.discard(key)
    # A withdrawal or a sign-in cannot come between this check and the write.
    with online_translation.holding(permit) as still_valid:
        if still_valid:
            if glosses:
                save(glosses)
            return glosses
    raise permission_error(asked_by)


def _ask_mymemory(word: str, source: str, native: str) -> list:
    query = urllib.parse.urlencode({"q": word, "langpair": f"{source}|{native}"})
    url = "https://api.mymemory.translated.net/get?" + query
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as error:
        raise DictionaryError(_msg(
            f"Không tra được từ điển trực tuyến: {error}",
            f"Online dictionary failed: {error}",
        )) from error
    return glosses_from_mymemory(payload, word)


def glosses_from_mymemory(payload: dict, word: str) -> list:
    if not isinstance(payload, dict):
        return []
    translated = str((payload.get("responseData") or {}).get("translatedText") or "").strip()
    if "MYMEMORY WARNING" in translated.upper():
        raise DictionaryError(_msg(
            "Hết lượt tra từ điển trực tuyến trong hôm nay. Thử lại sau.",
            "The online dictionary quota is used up for today. Try again later.",
        ))

    glosses = []
    for match in payload.get("matches") or []:
        if not isinstance(match, dict):
            continue
        segment = str(match.get("segment") or "").strip().lower()
        if segment and segment != word.lower():
            continue
        text = str(match.get("translation") or "").strip()
        if _usable_gloss(text, word):
            if text not in glosses:
                glosses.append(text)
    if not glosses and _usable_gloss(translated, word):
        glosses.append(translated)
    return glosses[:6]


def _usable_gloss(text: str, word: str) -> bool:
    if not text or text.lower() == word.lower():
        return False
    return "MYMEMORY WARNING" not in text.upper()


def _discard(path: str):
    if path and os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass
