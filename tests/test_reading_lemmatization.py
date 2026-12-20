"""Tests for hybrid offline + contextual AI lemmatization in Reading (PR #48 F1-F6)."""

from __future__ import annotations

import json
import sqlite3
import threading
import tkinter as tk
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import account_client
import account_server
import account_store
import ai_teacher
import config
import dictionary
import languages
import lemmatizer
import reading_app
import ui_common
from ai.base import AIError, LemmatizeWordRequest, sanitize_lemmatize_ai_payload
from ai.openai_provider import OpenAIProvider
from ai.service import AIService
from progress import Progress
from vocab_store import VocabStore
from vocabulary_model import entry_example


# ============================================================================
# F1. Conservative offline lemmatization (all 7 languages, no-pack + dict)
# ============================================================================

@pytest.mark.parametrize(
    "lang,surface",
    [
        # Tech Lead reproduced F1 failures
        ("nl", "groente"),
        ("nl", "kosten"),
        ("nl", "woorden"),
        ("nl", "paarden"),
        ("nl", "vrienden"),
        ("nl", "straten"),
        ("es", "cuando"),
        ("pt", "quando"),
        ("de", "Gebiet"),
        # Additional negative / base-word cases across all 7 languages
        ("nl", "huis"),
        ("nl", "fiets"),
        ("nl", "morgen"),
        ("nl", "samen"),
        ("nl", "gewoon"),
        ("nl", "werken"),
        ("nl", "reizen"),
        ("nl", "wegen"),
        ("nl", "prijzen"),
        ("nl", "meer"),
        ("en", "morning"),
        ("en", "building"),
        ("en", "called"),
        ("en", "passing"),
        ("en", "movies"),
        ("en", "aches"),
        ("en", "saw"),
        ("en", "rose"),
        ("en", "lives"),
        ("en", "leaves"),
        ("de", "Gedicht"),
        ("de", "Gesicht"),
        ("de", "Haus"),
        ("fr", "maison"),
        ("fr", "café"),
        ("es", "casa"),
        ("it", "quando"),
        ("it", "casa"),
        ("pt", "casa"),
    ],
)
def test_f1_no_pack_retains_surface_conservatively(lang, surface):
    res = lemmatizer.resolve_lemma(surface, lang, headword_exists=lambda _w, _l: False)
    assert res.lemma == surface
    assert res.source == "surface"
    assert res.changed is False


@pytest.mark.parametrize(
    "lang,surface",
    [
        ("nl", "groente"),
        ("nl", "kosten"),
        ("nl", "woorden"),
        ("nl", "paarden"),
        ("nl", "vrienden"),
        ("nl", "straten"),
        ("es", "cuando"),
        ("pt", "quando"),
        ("de", "Gebiet"),
        ("en", "building"),
        ("fr", "parler"),
        ("it", "quando"),
    ],
)
def test_f1_valid_dictionary_headword_never_overridden_by_suffix_rules(lang, surface):
    # Even when dictionary confirms BOTH the surface AND a stripped candidate,
    # a valid dictionary headword surface must be retained unchanged.
    def _oracle(cand, _l):
        return True  # Every probe appears in dictionary, including surface itself

    res = lemmatizer.resolve_lemma(surface, lang, headword_exists=_oracle)
    assert res.lemma == surface
    assert res.source == "surface"
    assert res.changed is False


@pytest.mark.parametrize(
    "lang,surface,expected",
    [
        # Dutch curated unambiguous irregulars
        ("nl", "ging", "gaan"),
        ("nl", "gingen", "gaan"),
        ("nl", "gegaan", "gaan"),
        ("nl", "liep", "lopen"),
        ("nl", "gelopen", "lopen"),
        ("nl", "was", "zijn"),
        ("nl", "waren", "zijn"),
        ("nl", "geweest", "zijn"),
        ("nl", "had", "hebben"),
        ("nl", "gehad", "hebben"),
        ("nl", "kocht", "kopen"),
        ("nl", "gekocht", "kopen"),
        ("nl", "schreef", "schrijven"),
        ("nl", "geschreven", "schrijven"),
        ("nl", "kinderen", "kind"),
        ("nl", "steden", "stad"),
        ("nl", "huizen", "huis"),
        ("nl", "brieven", "brief"),
        ("nl", "beter", "goed"),
        ("nl", "beste", "goed"),
        # English curated unambiguous irregulars
        ("en", "went", "go"),
        ("en", "children", "child"),
        ("en", "better", "good"),
        ("en", "written", "write"),
        ("en", "mice", "mouse"),
        # German curated irregulars (preserving German noun capitalization)
        ("de", "war", "sein"),
        ("de", "ging", "gehen"),
        ("de", "sprach", "sprechen"),
        ("de", "Häuser", "Haus"),
        ("de", "Kinder", "Kind"),
        ("de", "Bücher", "Buch"),
        # French curated irregulars (preserving accents & elision cleanup)
        ("fr", "suis", "être"),
        ("fr", "allé", "aller"),
        ("fr", "chevaux", "cheval"),
        ("fr", "yeux", "œil"),
        # Spanish / Italian / Portuguese curated irregulars
        ("es", "fui", "ser"),
        ("es", "hizo", "hacer"),
        ("es", "mejor", "bueno"),
        ("it", "sono", "essere"),
        ("it", "uomini", "uomo"),
        ("pt", "fui", "ser"),
        ("pt", "faço", "fazer"),
        ("pt", "são", "ser"),
    ],
)
def test_f1_curated_irregulars_all_seven_languages_offline(lang, surface, expected):
    res = lemmatizer.resolve_lemma(surface, lang, headword_exists=lambda _w, _l: False)
    assert res.lemma == expected
    assert res.source == "irregular"
    assert res.changed is True


def test_f1_french_elision_cleanup_preserves_accents():
    res = lemmatizer.resolve_lemma("l'école", "fr", headword_exists=lambda _w, _l: False)
    assert res.lemma == "école"
    assert res.surface == "école"
    assert res.source == "surface"


@pytest.mark.parametrize(
    "lang,surface,expected,known",
    [
        # Dutch: 't kofschip voicing & regular inflections with unique dict verification
        ("nl", "fietsten", "fietsen", {"fietsen"}),
        ("nl", "werkte", "werken", {"werken"}),
        ("nl", "gewerkt", "werken", {"werken"}),
        ("nl", "maakte", "maken", {"maken"}),
        ("nl", "gemaakt", "maken", {"maken"}),
        ("nl", "leefde", "leven", {"leven"}),
        ("nl", "gereisd", "reizen", {"reizen"}),
        ("nl", "speelde", "spelen", {"spelen"}),
        ("nl", "boeken", "boek", {"boek"}),
        ("nl", "tafels", "tafel", {"tafel"}),
        ("nl", "huisje", "huis", {"huis"}),
        ("nl", "grote", "groot", {"groot"}),
        ("nl", "werkt", "werken", {"werken"}),
        ("nl", "woorden", "woord", {"woord"}),
        ("nl", "vrienden", "vriend", {"vriend"}),
        ("nl", "straten", "straat", {"straat"}),
        # English
        ("en", "studies", "study", {"study"}),
        ("en", "movies", "movie", {"movie"}),
        ("en", "studied", "study", {"study"}),
        ("en", "running", "run", {"run"}),
        ("en", "stopped", "stop", {"stop"}),
        ("en", "calling", "call", {"call"}),
        ("en", "making", "make", {"make"}),
        ("en", "watches", "watch", {"watch"}),
        # German (lowercase verb + capitalized noun)
        ("de", "gemacht", "machen", {"machen"}),
        ("de", "gearbeitet", "arbeiten", {"arbeiten"}),
        ("de", "Tischen", "Tisch", {"Tisch"}),
        # French / Spanish / Italian / Portuguese
        ("fr", "parlaient", "parler", {"parler"}),
        ("es", "hablando", "hablar", {"hablar"}),
        ("it", "parlando", "parlare", {"parlare"}),
        ("pt", "falando", "falar", {"falar"}),
    ],
)
def test_f1_unique_dictionary_verified_inflections_all_seven_languages(
    lang, surface, expected, known
):
    res = lemmatizer.resolve_lemma(
        surface, lang, headword_exists=lambda w, _l: w in known
    )
    assert res.lemma == expected
    assert res.source == "dictionary"
    assert res.changed is True


@pytest.mark.parametrize(
    "lang,surface,known",
    [
        # Multiple plausible dictionary candidates -> ambiguous -> retain surface!
        ("nl", "paarden", {"paard", "paren"}),
        ("en", "axes", {"axe", "axis"}),
        ("en", "bases", {"base", "basis"}),
        ("en", "hoping", {"hop", "hope"}),
        ("es", "partiendo", {"parter", "partir"}),
    ],
)
def test_f1_ambiguous_multi_candidate_dictionary_hits_retain_surface(
    lang, surface, known
):
    res = lemmatizer.resolve_lemma(
        surface, lang, headword_exists=lambda w, _l: w in known
    )
    assert res.lemma == surface
    assert res.source == "surface"
    assert res.changed is False


def test_f1_existing_learner_vocab_does_not_prove_semantic_equivalence():
    # Learner has "groen" and "de pad" in vocab — neither may force lemmatization.
    s1 = lemmatizer.resolve_lemma(
        "groente",
        "nl",
        existing_words=["groen", "de groente"],
        headword_exists=lambda _w, _l: False,
    )
    assert s1.lemma == "groente"
    assert s1.changed is False

    # Even for irregulars, resolve_lemma returns canonical bare "pad", never
    # silently picking learner's "de pad" (which could conflict with "het pad").
    s2 = lemmatizer.resolve_lemma(
        "paden",
        "nl",
        existing_words=["de pad", "het pad"],
        headword_exists=lambda _w, _l: False,
    )
    assert s2.lemma == "pad"
    assert s2.source == "irregular"


def test_f1_dictionary_sqlite_preserves_german_capitalized_headword(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    dicts = tmp_path / "dicts"
    dicts.mkdir()

    # Dutch SQLite
    nl_db = dicts / "nl-en.sqlite3"
    conn = sqlite3.connect(nl_db)
    try:
        conn.execute(
            "CREATE TABLE simple_translation (written_rep TEXT, trans_list TEXT, max_score REAL)"
        )
        conn.executemany(
            "INSERT INTO simple_translation VALUES (?, ?, ?)",
            [
                ("fietsen", "to cycle | to bike", 1.0),
                ("gaan", "to go", 1.0),
                ("boek", "book", 1.0),
                ("groente", "vegetable", 1.0),
            ],
        )
        conn.commit()
    finally:
        conn.close()

    assert dictionary.has_headword("fietsen", "nl") is True
    assert dictionary.has_headword("fietsten", "nl") is False
    head1, gloss1 = dictionary.lookup_with_headword("fietsten", "nl", "en")
    assert head1 == "fietsen"
    assert "to cycle" in gloss1
    assert lemmatizer.resolve_lemma("boeken", "nl").lemma == "boek"
    assert lemmatizer.resolve_lemma("groente", "nl").lemma == "groente"

    # German SQLite with capitalized noun headwords
    de_db = dicts / "de-en.sqlite3"
    conn = sqlite3.connect(de_db)
    try:
        conn.execute(
            "CREATE TABLE simple_translation (written_rep TEXT, trans_list TEXT, max_score REAL)"
        )
        conn.executemany(
            "INSERT INTO simple_translation VALUES (?, ?, ?)",
            [
                ("Gebiet", "area | region", 1.0),
                ("Tisch", "table", 1.0),
            ],
        )
        conn.commit()
    finally:
        conn.close()

    assert dictionary.has_headword("Gebiet", "de") is True
    assert lemmatizer.resolve_lemma("Gebiet", "de").lemma == "Gebiet"
    s_tisch = lemmatizer.resolve_lemma("Tischen", "de")
    assert s_tisch.lemma == "Tisch"
    assert s_tisch.source == "dictionary"


# ============================================================================
# F3. Article-aware duplicate detection (Dutch, German, French)
# ============================================================================

def test_f3_conflicting_explicit_articles_are_distinct_senses(tmp_path):
    # Dutch: de pad (toad) vs het pad (path); de bal (ball) vs het bal (dance)
    nl_store = VocabStore(str(tmp_path / "nl_vocab.json"))
    nl_store.add("de pad", "con cóc")
    nl_store.add("de bal", "quả bóng")
    nl_store.add("de fiets", "xe đạp")

    # Conflicting explicit articles MUST NOT be treated as duplicates
    assert lemmatizer.inspect_existing_vocab_entry(nl_store, "het pad", "nl").status == "none"
    assert lemmatizer.find_existing_vocab_entry(nl_store, "het pad", "nl") is None
    assert lemmatizer.inspect_existing_vocab_entry(nl_store, "het bal", "nl").status == "none"
    assert lemmatizer.find_existing_vocab_entry(nl_store, "het bal", "nl") is None

    # Equivalent bare <-> single articled entry still detected
    eq = lemmatizer.inspect_existing_vocab_entry(nl_store, "fiets", "nl")
    assert eq.status == "equivalent"
    assert eq.entry["word"] == "de fiets"
    assert lemmatizer.find_existing_vocab_entry(nl_store, "fiets", "nl")["word"] == "de fiets"

    # Exact match detected
    ex = lemmatizer.inspect_existing_vocab_entry(nl_store, "de pad", "nl")
    assert ex.status == "exact"
    assert ex.entry["word"] == "de pad"

    # Once both "de pad" and "het pad" exist, bare "pad" is AMBIGUOUS (entry=None)
    assert nl_store.add("het pad", "con đường mòn") is True
    amb = lemmatizer.inspect_existing_vocab_entry(nl_store, "pad", "nl")
    assert amb.status == "ambiguous"
    assert amb.entry is None
    assert {e["word"] for e in amb.candidates} == {"de pad", "het pad"}
    assert lemmatizer.find_existing_vocab_entry(nl_store, "pad", "nl") is None

    # German: der Band (volume) / die Band (music band) / das Band (ribbon)
    de_store = VocabStore(str(tmp_path / "de_vocab.json"))
    de_store.add("der Band", "tập sách")
    assert lemmatizer.find_existing_vocab_entry(de_store, "die Band", "de") is None
    assert lemmatizer.find_existing_vocab_entry(de_store, "das Band", "de") is None
    de_store.add("die Band", "ban nhạc")
    assert lemmatizer.find_existing_vocab_entry(de_store, "das Band", "de") is None
    assert lemmatizer.inspect_existing_vocab_entry(de_store, "Band", "de").status == "ambiguous"

    # French: le tour (turn/trip) vs la tour (tower); l'école <-> école
    fr_store = VocabStore(str(tmp_path / "fr_vocab.json"))
    fr_store.add("le tour", "vòng quay")
    fr_store.add("l'école", "trường học")
    assert lemmatizer.find_existing_vocab_entry(fr_store, "la tour", "fr") is None
    assert lemmatizer.find_existing_vocab_entry(fr_store, "école", "fr")["word"] == "l'école"
    fr_store.add("la tour", "ngọn tháp")
    assert lemmatizer.inspect_existing_vocab_entry(fr_store, "tour", "fr").status == "ambiguous"


# ============================================================================
# F4. Strict AI & HTTP validation + F5 server rate/concurrency controls
# ============================================================================

@pytest.mark.parametrize(
    "bad_payload",
    [
        None,
        "not-a-dict",
        [],
        {},
        {"lemma": None, "meaning": "bogus"},
        {"lemma": 123, "meaning": "bogus"},
        {"lemma": True, "meaning": "bogus"},
        {"lemma": ["go"], "meaning": "bogus"},
        {"lemma": {"word": "go"}, "meaning": "bogus"},
        {"lemma": ""},
        {"lemma": "   "},
        {"lemma": "bad\nmultiline", "meaning": "bogus"},
        {"lemma": "bad\rcarriage"},
        {"lemma": "one two three four five"},
        {"lemma": "..."},
        {"lemma": "12345"},
        {"lemma": "go", "meaning": 999},
        {"lemma": "go", "meaning": ["to go"]},
        {"lemma": "go", "part_of_speech": ["verb"]},
        {"lemma": "go", "note": {"k": "v"}},
    ],
)
def test_f4_sanitize_rejects_malformed_payloads_strictly(bad_payload):
    with pytest.raises(AIError):
        sanitize_lemmatize_ai_payload(bad_payload, fallback_word="saw")

    # Invalid AI output must NEVER overwrite a valid offline suggestion!
    res = lemmatizer.resolve_lemma(
        "went",
        "en",
        headword_exists=lambda _w, _l: False,
        ai_resolver=lambda *_a, p=bad_payload: p,
    )
    assert res.lemma == "go"
    assert res.source == "irregular"
    assert res.meaning_hint == ""


def test_f4_openai_provider_bounds_tokens_and_validates_language(monkeypatch):
    provider = OpenAIProvider()
    captured = {}

    def _fake_chat_json(system_prompt, user_prompt, temperature=0.2, max_tokens=None):
        captured["system"] = system_prompt
        captured["user"] = user_prompt
        captured["temperature"] = temperature
        captured["max_tokens"] = max_tokens
        return {
            "lemma": "opbellen",
            "meaning": "gọi điện",
            "part_of_speech": "verb",
            "note": "động từ tách được",
        }

    monkeypatch.setattr(provider, "_chat_json", _fake_chat_json)
    res = provider.lemmatize_word(
        LemmatizeWordRequest(
            word="bel",
            sentence="Ik bel je morgen op.",
            study_language=languages.resolve_language("nl"),
            native_label="Tiếng Việt",
        )
    )
    assert res.lemma == "opbellen"
    assert res.meaning == "gọi điện"
    assert res.part_of_speech == "verb"
    assert captured["temperature"] == 0.1
    assert captured["max_tokens"] == 160

    # Unsupported study language rejected BEFORE calling _chat_json
    called = []
    monkeypatch.setattr(provider, "_chat_json", lambda *a, **k: called.append(1))
    with pytest.raises(AIError):
        provider.lemmatize_word(LemmatizeWordRequest(word="test", study_language=None))
    assert called == []


def test_f4_ai_service_preserves_account_proxy_with_explicit_language(monkeypatch):
    proxy_calls = []
    provider_calls = []

    class _SpyProvider:
        def lemmatize_word(self, req):
            provider_calls.append(req)
            raise AssertionError("Direct provider must not be called when account proxy active")

    monkeypatch.setattr(config, "uses_account_server", lambda: True)
    monkeypatch.setattr(
        account_client,
        "lemmatize_word",
        lambda word, sentence="", *, language_code=None, native_language=None, token=None: (
            proxy_calls.append((word, sentence, language_code, native_language))
            or {"lemma": "see", "meaning": "nhìn thấy", "part_of_speech": "verb", "note": ""}
        ),
    )

    svc = AIService(provider=_SpyProvider())
    res = svc.lemmatize_word(
        "saw",
        "He saw a bird.",
        language_code="en",
        native_code="vi",
    )
    assert res.lemma == "see"
    assert proxy_calls == [("saw", "He saw a bird.", "en", "vi")]
    assert provider_calls == []

    # Invalid explicit language rejected before proxy/provider
    with pytest.raises(AIError):
        svc.lemmatize_word("saw", "", language_code="xx", native_code="vi")
    with pytest.raises(AIError):
        svc.lemmatize_word("saw", "", language_code="en", native_code="fr")
    assert len(proxy_calls) == 1


def _raw_post(url: str, body: dict, token: str = "") -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_f4_f5_account_server_lemmatize_validation_auth_and_rate_limit(monkeypatch, tmp_path):
    account_server._reset_lemmatize_guard()
    accounts_dir = tmp_path / "accounts"
    accounts_dir.mkdir(parents=True, exist_ok=True)
    folder = str(accounts_dir)
    account_store.add_user("tester", "StrongPass123!", folder=folder)
    token = account_store.login("tester", "StrongPass123!", folder=folder)

    orig_user_for_token = account_store.user_for_token
    monkeypatch.setattr(
        account_store,
        "user_for_token",
        lambda token_value, folder_arg=None: orig_user_for_token(
            token_value, folder=folder
        ),
    )

    ai_calls = []
    ai_response = {
        "result": {
            "lemma": "het huis",
            "meaning": "ngôi nhà",
            "part_of_speech": "noun",
            "note": "số nhiều của huis",
        }
    }

    def _fake_ai_lemmatize(word, sentence="", profile=None, native_label=None, **_kw):
        ai_calls.append((word, sentence, (profile or {}).get("code"), native_label))
        return ai_response["result"]

    monkeypatch.setattr(ai_teacher, "lemmatize_word", _fake_ai_lemmatize)

    server = ThreadingHTTPServer(("127.0.0.1", 0), account_server.Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    endpoint = f"http://127.0.0.1:{port}/api/lemmatize"
    monkeypatch.setattr(config, "ACCOUNT_SERVER_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setattr(config, "ACCOUNT_TOKEN", token)
    monkeypatch.setattr(config, "active_code", lambda: "nl")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    try:
        # 1. Valid authenticated request succeeds
        data = account_client.lemmatize_word("huizen", "De huizen zijn oud.")
        assert data["lemma"] == "het huis"
        assert len(ai_calls) == 1

        # 2. Unsupported study language rejected with 400 — NEVER invokes provider
        for bad_lang in ("xx", "", None, 123, "zz"):
            status, body = _raw_post(
                endpoint,
                {"word": "huis", "sentence": "", "language": bad_lang, "native": "vi"},
                token=token,
            )
            assert status == 400
            assert "error" in body
        assert len(ai_calls) == 1

        # 3. Unsupported native language rejected with 400 — NEVER invokes provider
        for bad_native in ("fr", "de", "", None, 42):
            status, body = _raw_post(
                endpoint,
                {"word": "huis", "sentence": "", "language": "nl", "native": bad_native},
                token=token,
            )
            assert status == 400
            assert "error" in body
        assert len(ai_calls) == 1

        # 4. Malformed word / sentence rejected with 400 — NEVER invokes provider
        for bad_body in (
            {"word": 123, "sentence": "", "language": "nl", "native": "vi"},
            {"word": "   ", "sentence": "", "language": "nl", "native": "vi"},
            {"word": "a\nb", "sentence": "", "language": "nl", "native": "vi"},
            {"word": "???", "sentence": "", "language": "nl", "native": "vi"},
            {"word": "x" * 121, "sentence": "", "language": "nl", "native": "vi"},
            {"word": "huis", "sentence": ["bad"], "language": "nl", "native": "vi"},
            {"word": "huis", "sentence": "a" * 1201, "language": "nl", "native": "vi"},
        ):
            status, _body = _raw_post(endpoint, bad_body, token=token)
            assert status == 400
        assert len(ai_calls) == 1

        # 5. Unauthenticated request rejected with 401 — NEVER invokes provider
        status, _body = _raw_post(
            endpoint,
            {"word": "huis", "sentence": "", "language": "nl", "native": "vi"},
            token="invalid-token",
        )
        assert status == 401
        assert len(ai_calls) == 1

        # 6. Malformed provider output rejected safely with generic 400 (no leak)
        ai_response["result"] = {"lemma": 12345, "meaning": "SECRET_INTERNAL"}
        status, body = _raw_post(
            endpoint,
            {"word": "huis", "sentence": "", "language": "nl", "native": "vi"},
            token=token,
        )
        assert status == 400
        assert "SECRET_INTERNAL" not in body.get("error", "")
        ai_response["result"] = {
            "lemma": "het huis",
            "meaning": "ngôi nhà",
            "part_of_speech": "noun",
            "note": "",
        }

        # 7. F5 per-account rate limit returns 429 without invoking provider
        tight_guard = account_server._LemmatizeUsageGuard(
            max_per_window=2, window_seconds=60.0, max_concurrent_per_user=1
        )
        monkeypatch.setattr(account_server, "_LEMMATIZE_GUARD", tight_guard)
        calls_before = len(ai_calls)
        s1, _ = _raw_post(
            endpoint,
            {"word": "huis", "sentence": "", "language": "nl", "native": "vi"},
            token=token,
        )
        s2, _ = _raw_post(
            endpoint,
            {"word": "fiets", "sentence": "", "language": "nl", "native": "vi"},
            token=token,
        )
        s3, body3 = _raw_post(
            endpoint,
            {"word": "boom", "sentence": "", "language": "nl", "native": "vi"},
            token=token,
        )
        assert (s1, s2, s3) == (200, 200, 429)
        assert "error" in body3
        assert len(ai_calls) == calls_before + 2
    finally:
        account_server._reset_lemmatize_guard()
        server.shutdown()
        server.server_close()


# ============================================================================
# F2, F3, F5, F6: ReadingApp popup async races, caching, articles, ScreenGuard
# ============================================================================

@pytest.fixture(scope="module")
def tk_root():
    root = tk.Tk()
    root.withdraw()
    yield root
    try:
        root.destroy()
    except tk.TclError:
        pass


def _make_minimal_reading_app(window, store, progress):
    app = reading_app.ReadingApp.__new__(reading_app.ReadingApp)
    app.window = window
    app.store = store
    app.progress = progress
    app._word_popup = None
    app._emergency_btn = None
    return app


def test_f2_race1_ai_changes_word_while_save_lookup_pending(monkeypatch, tmp_path, tk_root):
    """Reproduced race 1: AI changes 'saw' -> 'see' while Save lookup for 'saw' is pending.
    Must NEVER save 'see = a cutting tool'."""
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "en")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "account_user_id", lambda: 7)
    monkeypatch.setattr(config, "account_token", lambda: "tok-1")
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: True)

    pending = []
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, on_err: pending.append((work, on_ok, on_err)),
    )
    monkeypatch.setattr(
        dictionary,
        "lookup_with_headword",
        lambda q, s, n: ("saw", ["a cutting tool"]) if q == "saw" else ("see", ["to look"]),
    )
    monkeypatch.setattr(
        ai_teacher,
        "lemmatize_word",
        lambda w, s="", **_kw: {"lemma": "see", "meaning": "to see", "part_of_speech": "verb", "note": ""},
    )

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = _make_minimal_reading_app(window, store, progress)
        passage = tk.Text(window)
        passage.insert("1.0", "He saw a bird.")
        passage.pack()

        def _drive(pop):
            # 1. Start Save lookup for "saw" (pending[0])
            pop._save_action()
            assert len(pending) == 1
            # 2. Start AI refine for "saw" (pending[1]) and let AI finish FIRST
            pop._ai_refine_action()
            assert len(pending) == 2
            ai_work, ai_ok, _ = pending.pop(1)
            ai_ok(ai_work())
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "to see"
            # 3. Now stale Save lookup for "saw" returns "a cutting tool" -> MUST BE DISCARDED!
            save_work, save_ok, _ = pending.pop(0)
            save_ok(save_work())
            assert store.count() == 0
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "to see"
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
        assert store.count() == 0
    finally:
        window.destroy()


def test_f2_race2_user_changes_word_while_save_lookup_pending(monkeypatch, tmp_path, tk_root):
    """Reproduced race 2: User changes 'saw' -> 'bird' while Save lookup is pending.
    Must NEVER save 'bird = a cutting tool'."""
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "en")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "account_user_id", lambda: 7)
    monkeypatch.setattr(config, "account_token", lambda: "tok-1")
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: False)

    pending = []
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, on_err: pending.append((work, on_ok, on_err)),
    )
    monkeypatch.setattr(
        dictionary,
        "lookup_with_headword",
        lambda q, s, n: ("saw", ["a cutting tool"]),
    )

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = _make_minimal_reading_app(window, store, progress)
        passage = tk.Text(window)
        passage.insert("1.0", "He saw a bird.")
        passage.pack()

        def _drive(pop):
            pop._save_action()
            assert len(pending) == 1
            # Non-keyboard programmatic edit (paste/trace) changes target to "bird"
            pop._word_var.set("bird")
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert store.count() == 0
            assert pop._meaning_var.get() == ""
            assert pop._word_var.get() == "bird"
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
        assert store.count() == 0
    finally:
        window.destroy()


def test_f2_race3_user_edits_word_while_ai_returns_other_lemma_meaning(
    monkeypatch, tmp_path, tk_root
):
    """Reproduced race 3: User edits word while AI returns meaning for another lemma.
    Must NEVER pair edited word 'saw' with AI meaning 'to see'."""
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "en")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "account_user_id", lambda: 7)
    monkeypatch.setattr(config, "account_token", lambda: "tok-1")
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: True)

    pending = []
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, on_err: pending.append((work, on_ok, on_err)),
    )
    monkeypatch.setattr(
        ai_teacher,
        "lemmatize_word",
        lambda w, s="", **_kw: {"lemma": "see", "meaning": "to see", "part_of_speech": "verb", "note": ""},
    )

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = _make_minimal_reading_app(window, store, progress)
        passage = tk.Text(window)
        passage.insert("1.0", "He saw a bird.")
        passage.pack()

        def _drive(pop):
            pop._ai_refine_action()
            assert len(pending) == 1
            # User edits word (even back to "saw") via paste/non-keyboard trace
            pop._word_var.set("saw ")
            pop._word_var.set("saw")
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            # BOTH lemma AND meaning from stale AI response must be rejected!
            assert pop._word_var.get() == "saw"
            assert pop._meaning_var.get() == ""
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
        assert store.count() == 0
    finally:
        window.destroy()


def test_f2_account_or_language_change_invalidates_pending_callbacks(
    monkeypatch, tmp_path, tk_root
):
    scope_state = {"lang": "nl", "native": "vi", "uid": 1, "token": "tok-a"}
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: scope_state["lang"])
    monkeypatch.setattr(config, "native_code", lambda: scope_state["native"])
    monkeypatch.setattr(config, "account_user_id", lambda: scope_state["uid"])
    monkeypatch.setattr(config, "account_token", lambda: scope_state["token"])
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: True)

    pending = []
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, on_err: pending.append((work, on_ok, on_err)),
    )
    monkeypatch.setattr(
        dictionary,
        "lookup_with_headword",
        lambda q, s, n: (q, ["xe đạp"]),
    )

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = _make_minimal_reading_app(window, store, progress)
        passage = tk.Text(window)
        passage.insert("1.0", "Ik koop een fiets.")
        passage.pack()

        # Switch account while Save lookup pending -> must NOT write to store!
        def _drive_account_switch(pop):
            pop._save_action()
            assert len(pending) == 1
            scope_state["uid"] = 2
            scope_state["token"] = "tok-b"
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert store.count() == 0
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_account_switch)
        app._open_word_popup(passage, "fiets", "1.12", "1.17", "1.14", 100, 100)
        assert store.count() == 0

        # Switch language while Translate pending -> must NOT update popup!
        scope_state["lang"] = "nl"

        def _drive_lang_switch(pop):
            pop._translate_action()
            assert len(pending) == 1
            scope_state["lang"] = "en"
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert pop._meaning_var.get() == ""
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_lang_switch)
        app._open_word_popup(passage, "fiets", "1.12", "1.17", "1.14", 100, 100)
    finally:
        window.destroy()


def test_f5_explicit_ai_button_scoped_cache_and_dedupe(monkeypatch, tmp_path, tk_root):
    scope_state = {"lang": "en", "native": "vi", "uid": 10, "token": "tok-10"}
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: scope_state["lang"])
    monkeypatch.setattr(config, "native_code", lambda: scope_state["native"])
    monkeypatch.setattr(config, "account_user_id", lambda: scope_state["uid"])
    monkeypatch.setattr(config, "account_token", lambda: scope_state["token"])
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: True)

    pending = []
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, on_err: pending.append((work, on_ok, on_err)),
    )
    ai_calls = []
    monkeypatch.setattr(
        ai_teacher,
        "lemmatize_word",
        lambda w, s="", *, language_code=None, native_code=None: (
            ai_calls.append((w, s, language_code, native_code))
            or {"lemma": "see", "meaning": "nhìn thấy", "part_of_speech": "verb", "note": "past of see"}
        ),
    )

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = _make_minimal_reading_app(window, store, progress)
        passage = tk.Text(window)
        passage.insert("1.0", "He saw a bird.")
        passage.pack()

        # 1. Opening popup fires ZERO automatic AI calls!
        def _drive_first(pop):
            assert pending == []
            assert ai_calls == []
            # Explicit click starts ONE request; second click while pending is deduplicated!
            pop._ai_refine_action()
            pop._ai_refine_action()
            assert len(pending) == 1
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "nhìn thấy"
            assert ai_calls == [("saw", "He saw a bird.", "en", "vi")]
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_first)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 2. Reopening popup in SAME scope & clicking AI hits cache -> ZERO new AI calls!
        def _drive_cached(pop):
            pop._ai_refine_action()
            assert pending == []
            assert len(ai_calls) == 1
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "nhìn thấy"
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_cached)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 3. Switching account invalidates cache scope -> issues fresh scoped request
        scope_state["uid"] = 11
        scope_state["token"] = "tok-11"

        def _drive_new_account(pop):
            pop._ai_refine_action()
            assert len(pending) == 1
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert len(ai_calls) == 2
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_new_account)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
    finally:
        window.destroy()


def test_f3_f6_popup_articles_screenguard_grab_release_and_post_destroy_safety(
    monkeypatch, tmp_path, tk_root
):
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "nl")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "account_user_id", lambda: 0)
    monkeypatch.setattr(config, "account_token", lambda: "")
    monkeypatch.setattr(dictionary, "has_headword", lambda w, _l: w == "fietsen")
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: False)

    pending = []
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, on_err: pending.append((work, on_ok, on_err)),
    )
    monkeypatch.setattr(
        dictionary,
        "lookup_with_headword",
        lambda q, s, n: ("fietsen", ["đạp xe"]) if q == "fietsen" else ("", []),
    )

    store = VocabStore(str(tmp_path / "vocab.json"))
    store.add("de pad", "con cóc")
    progress = Progress(str(tmp_path / "progress.json"))

    window = tk.Toplevel(tk_root)
    window.geometry("600x400+50+50")
    try:
        app = _make_minimal_reading_app(window, store, progress)
        pause_calls = []
        emergency_calls = []

        class _GuardSpy:
            def pause_enforcement(self):
                pause_calls.append("pause")

            def resume_enforcement(self, **_kw):
                pause_calls.append("resume")

        app.guard = _GuardSpy()
        app._emergency_exit = lambda: emergency_calls.append("emergency")

        em_btn = tk.Button(window, text="Thoát khẩn cấp", command=app._emergency_exit)
        em_btn.pack(side=tk.BOTTOM, anchor="e")
        app._emergency_btn = em_btn

        passage = tk.Text(window)
        passage.insert("1.0", "Wij fietsten langs het pad naar het park.")
        passage.pack(fill=tk.BOTH, expand=True)
        window.update_idletasks()

        # 1. Save "het pad" when "de pad" exists -> ALLOWED (distinct articles) + example saved
        def _drive_het_pad(pop):
            assert isinstance(pop, tk.Frame) and not isinstance(pop, tk.Toplevel)
            assert pause_calls == []
            pop._word_var.set("het pad")
            pop._meaning_var.set("con đường mòn")
            pop._save_action()
            assert store.index_of("het pad") is not None
            saved = store.get(store.index_of("het pad"))
            assert entry_example(saved) == "Wij fietsten langs het pad naar het park."
            # Now test bare "pad" -> AMBIGUOUS (both de pad & het pad exist), must NOT add bare "pad"
            pop._word_var.set("pad")
            pop._meaning_var.set("something")
            pop._save_action()
            assert store.index_of("pad") is None
            assert "de pad" in pop._result_label.cget("text")
            assert "het pad" in pop._result_label.cget("text")
            # Dismiss via Escape -> closes cleanly and releases grab
            pop.event_generate("<Escape>")
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_het_pad)
        app._open_word_popup(passage, "pad", "1.23", "1.26", "1.24", 100, 100)
        assert pause_calls == []
        assert window.grab_current() is None

        # 2. Late callback arriving AFTER popup destruction is ignored cleanly (no error/write)
        def _drive_destroy_then_late_callback(pop):
            assert pop._suggestion.lemma == "fietsen"
            pop._save_action()
            assert len(pending) == 1
            pop._close_action()
            assert not pop.winfo_exists()
            work, on_ok, _ = pending.pop(0)
            on_ok(work())  # Must be a safe no-op!
            assert store.index_of("fietsen") is None

        monkeypatch.setattr(window, "wait_window", _drive_destroy_then_late_callback)
        app._open_word_popup(passage, "fietsten", "1.4", "1.12", "1.6", 100, 100)
        assert window.grab_current() is None

        # 3. Failure during overlay setup releases grab and cleans up _word_popup
        monkeypatch.setattr(
            app,
            "_place_word_overlay",
            lambda *_a: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        with pytest.raises(RuntimeError, match="boom"):
            app._open_word_popup(passage, "fietsten", "1.4", "1.12", "1.6", 100, 100)
        assert app._word_popup is None
        assert window.grab_current() is None
        assert pause_calls == []
    finally:
        window.destroy()


def test_f6_outside_click_on_emergency_button_dismisses_and_triggers_emergency(
    monkeypatch, tmp_path, tk_root
):
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "nl")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "account_user_id", lambda: 0)
    monkeypatch.setattr(config, "account_token", lambda: "")
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: False)

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    window.geometry("640x480+80+80")
    window.deiconify()
    try:
        app = _make_minimal_reading_app(window, store, progress)
        emergency_calls = []
        app._emergency_exit = lambda: emergency_calls.append("triggered")
        em_btn = tk.Button(window, text="Thoát khẩn cấp", command=app._emergency_exit)
        em_btn.pack(side=tk.BOTTOM, anchor="e")
        app._emergency_btn = em_btn

        passage = tk.Text(window)
        passage.insert("1.0", "Hallo wereld.")
        passage.pack(fill=tk.BOTH, expand=True)
        window.update()

        def _drive_click_emergency(pop):
            pop.update()
            # Overlay must not cover the Emergency Exit button vertically
            pop_bottom = pop.winfo_rooty() + pop.winfo_height()
            em_top = em_btn.winfo_rooty()
            assert pop_bottom <= em_top or not em_btn.winfo_ismapped()

            # Simulate clicking on the Emergency Exit button while overlay holds grab
            ex = em_btn.winfo_rootx() + max(1, em_btn.winfo_width() // 2)
            ey = em_btn.winfo_rooty() + max(1, em_btn.winfo_height() // 2)
            pop.event_generate("<Button-1>", rootx=ex, rooty=ey)
            window.update()

        monkeypatch.setattr(window, "wait_window", _drive_click_emergency)
        app._open_word_popup(passage, "Hallo", "1.0", "1.5", "1.1", 90, 90)
        window.update()
        assert app._word_popup is None
        assert window.grab_current() is None
        assert emergency_calls == ["triggered"]
    finally:
        window.destroy()


def test_f2_toggle_and_different_headword_confirmation_and_f4_popup_fallback(
    monkeypatch, tmp_path, tk_root
):
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "en")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "account_user_id", lambda: 1)
    monkeypatch.setattr(config, "account_token", lambda: "tok-1")
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: True)

    pending = []
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, on_err: pending.append((work, on_ok, on_err)),
    )
    monkeypatch.setattr(
        dictionary,
        "lookup_with_headword",
        lambda q, s, n: ("go", ["đi"]) if q in ("went", "go") else ("see", ["nhìn thấy"]),
    )

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = _make_minimal_reading_app(window, store, progress)
        passage = tk.Text(window)
        passage.insert("1.0", "He went home and saw a bird.")
        passage.pack()

        # 1. Toggling form invalidates pending Save lookup & clears non-edited meaning
        def _drive_toggle_invalidates(pop):
            assert pop._word_var.get() == "go"
            pop._save_action()
            assert len(pending) == 1
            pop._toggle_word_form()
            assert pop._word_var.get() == "went"
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert store.count() == 0
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_toggle_invalidates)
        app._open_word_popup(passage, "went", "1.3", "1.7", "1.4", 100, 100)

        # 2. Save lookup matching a DIFFERENT headword ("see" for "saw") requires re-confirm
        def _drive_different_headword(pop):
            assert pop._word_var.get() == "saw"
            pop._save_action()
            assert len(pending) == 1
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            # Must NOT have silently saved yet; updates field & meaning for explicit confirm
            assert store.count() == 0
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "nhìn thấy"
            # Second explicit Save confirms and saves "see = nhìn thấy"
            pop._save_action()
            assert store.index_of("see") is not None
            assert store.get(store.index_of("see"))["meaning"] == "nhìn thấy"
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_different_headword)
        app._open_word_popup(passage, "saw", "1.17", "1.20", "1.18", 100, 100)

        # 3. F4: Malformed AI payload or 404 error in popup NEVER overwrites offline suggestion
        monkeypatch.setattr(
            ai_teacher,
            "lemmatize_word",
            lambda *_a, **_k: {"lemma": 999, "meaning": "bad"},
        )

        def _drive_bad_ai_and_404(pop):
            assert pop._word_var.get() == "go"
            pop._ai_refine_action()
            assert len(pending) == 1
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert pop._word_var.get() == "go"
            assert pop._meaning_var.get() == ""

            # Now simulate HTTP 404 error -> keeps offline suggestion & stays responsive
            monkeypatch.setattr(
                ai_teacher,
                "lemmatize_word",
                lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("404 not found")),
            )
            pop._ai_refine_action()
            assert len(pending) == 1
            work2, on_ok2, on_err2 = pending.pop(0)
            try:
                on_ok2(work2())
            except Exception as exc:
                on_err2(exc)
            assert pop._word_var.get() == "go"
            assert pop._meaning_var.get() == ""
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_bad_ai_and_404)
        app._open_word_popup(passage, "went", "1.3", "1.7", "1.4", 100, 100)
    finally:
        window.destroy()


def test_f6_outside_click_not_on_emergency_dismisses_without_triggering_emergency(
    monkeypatch, tmp_path, tk_root
):
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "nl")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "account_user_id", lambda: 0)
    monkeypatch.setattr(config, "account_token", lambda: "")
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: False)

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    window.geometry("640x480+80+80")
    window.deiconify()
    try:
        app = _make_minimal_reading_app(window, store, progress)
        emergency_calls = []
        app._emergency_exit = lambda: emergency_calls.append("triggered")
        em_btn = tk.Button(window, text="Thoát khẩn cấp", command=app._emergency_exit)
        em_btn.pack(side=tk.BOTTOM, anchor="e")
        app._emergency_btn = em_btn

        passage = tk.Text(window)
        passage.insert("1.0", "Hallo wereld.")
        passage.pack(fill=tk.BOTH, expand=True)
        window.update()

        def _drive_click_outside(pop):
            pop.update()
            # Click far outside both pop and emergency button
            pop.event_generate("<Button-1>", rootx=window.winfo_rootx() + 5, rooty=window.winfo_rooty() + 5)
            window.update()

        monkeypatch.setattr(window, "wait_window", _drive_click_outside)
        app._open_word_popup(passage, "Hallo", "1.0", "1.5", "1.1", 300, 200)
        window.update()
        assert app._word_popup is None
        assert window.grab_current() is None
        assert emergency_calls == []
    finally:
        window.destroy()
