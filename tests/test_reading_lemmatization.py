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
    monkeypatch.setenv("LEMMATIZE_QUOTA_DIR", str(tmp_path))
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

        # 7. F5 persistent per-account rate limit returns 429 without invoking provider
        tight_guard = account_server._LemmatizeUsageGuard(
            db_path=str(tmp_path / "tight_quota.db"),
            max_per_window=2,
            window_seconds=60.0,
            max_per_user_day=10,
            max_global_day=50,
            max_concurrent_per_user=1,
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

        # 2. Save lookup matching a DIFFERENT headword ("see" for "saw") must NOT silently
        # adopt "see", fill its gloss into meaning_var, or save under "saw".
        def _drive_different_headword(pop):
            assert pop._word_var.get() == "saw"
            pop._save_action()
            assert len(pending) == 1
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert store.count() == 0
            assert pop._word_var.get() == "saw"
            assert pop._meaning_var.get() == ""
            assert "see" in pop._result_label.cget("text")
            # User explicitly edits word to "see" and enters/looks up meaning -> saves cleanly
            pop._word_var.set("see")
            pop._save_action()
            assert len(pending) == 1
            work2, on_ok2, _ = pending.pop(0)
            on_ok2(work2())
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


# ============================================================================
# B1. Word/meaning provenance, empty-word rejection & conservative Reading dict
# ============================================================================

def test_b1_completed_dict_and_ai_meanings_invalidated_on_word_edit_and_toggle(
    monkeypatch, tmp_path, tk_root
):
    """Completed dictionary or AI auto-meanings must be cleared when word changes."""
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "en")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "uses_account_server", lambda: False)
    monkeypatch.setattr(config, "account_user_id", lambda: 0)
    monkeypatch.setattr(config, "account_token", lambda: "")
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
        lambda q, s, n: ("saw", ["a cutting tool"]) if q == "saw" else ("", []),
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

        # 1. Completed dictionary result followed by manual word edit -> NEVER saves bird = a cutting tool
        def _drive_dict_then_edit(pop):
            pop._translate_action()
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert pop._meaning_var.get() == "a cutting tool"
            pop._word_var.set("bird")
            assert pop._meaning_var.get() == ""
            pop._save_action()
            assert len(pending) == 1  # triggers lookup for "bird", does NOT save stale gloss
            w2, ok2, _ = pending.pop(0)
            ok2(w2())
            assert store.count() == 0
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_dict_then_edit)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 2. Completed AI result followed by manual word edit -> clears AI meaning
        def _drive_ai_then_edit(pop):
            pop._ai_refine_action()
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "to see"
            pop._word_var.set("bird")
            assert pop._meaning_var.get() == ""
            assert store.count() == 0
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_ai_then_edit)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 3. Surface/base toggle with already resolved auto meaning -> clears auto meaning
        def _drive_toggle_clears_auto(pop):
            pop._ai_refine_action()
            # Served from cache for same scope/word/sentence
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "to see"
            pop._toggle_word_form()
            assert pop._word_var.get() == "saw"
            assert pop._meaning_var.get() == ""
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_toggle_clears_auto)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 4. Empty target word rejected instead of silently restoring previous lemma
        def _drive_empty_word_rejected(pop):
            pop._meaning_var.set("đi")
            pop._word_var.set("   ")
            pop._save_action()
            assert store.count() == 0
            assert pending == []
            pop._translate_action()
            assert pending == []
            pop._ai_refine_action()
            assert pending == []
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_empty_word_rejected)
        app._open_word_popup(passage, "went", "1.0", "1.2", "1.1", 100, 100)
        assert store.count() == 0
    finally:
        window.destroy()


def test_b1_manual_meaning_preserved_as_draft_and_requires_reconfirmation(
    monkeypatch, tmp_path, tk_root
):
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "en")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "uses_account_server", lambda: False)
    monkeypatch.setattr(config, "account_user_id", lambda: 0)
    monkeypatch.setattr(config, "account_token", lambda: "")
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: False)

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = _make_minimal_reading_app(window, store, progress)
        passage = tk.Text(window)
        passage.insert("1.0", "He saw a bird.")
        passage.pack()

        def _drive_manual_draft(pop):
            # Enter manual meaning for "saw"
            pop._meaning_var.set("con chim")
            # Change word to "bird" -> manual draft preserved, confirmation required!
            pop._word_var.set("bird")
            assert pop._meaning_var.get() == "con chim"
            # First Save prompts for explicit confirmation, does NOT save yet
            pop._save_action()
            assert store.count() == 0
            assert "bird" in pop._result_label.cget("text")
            # Changing word again resets confirmation
            pop._word_var.set("sparrow")
            assert pop._meaning_var.get() == "con chim"
            pop._save_action()
            assert store.count() == 0
            # Second Save on unchanged "sparrow" confirms and saves!
            pop._save_action()
            assert store.index_of("sparrow") is not None
            assert store.get(store.index_of("sparrow"))["meaning"] == "con chim"
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_manual_draft)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
    finally:
        window.destroy()


def test_b1_ambiguous_dutch_paarden_and_different_headword_in_translate_and_save(
    monkeypatch, tmp_path, tk_root
):
    """Ambiguous Dutch 'paarden' with both 'paard' and 'paren' in WikDict SQLite must stay
    conservative throughout resolve_lemma, dictionary.lookup_with_headword, Translate, and Save."""
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "nl")
    monkeypatch.setattr(config, "native_code", lambda: "en")
    monkeypatch.setattr(config, "uses_account_server", lambda: False)
    monkeypatch.setattr(config, "account_user_id", lambda: 0)
    monkeypatch.setattr(config, "account_token", lambda: "")
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: False)

    dicts = tmp_path / "dicts"
    dicts.mkdir()
    db_path = dicts / "nl-en.sqlite3"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "CREATE TABLE simple_translation (written_rep TEXT, trans_list TEXT, max_score REAL)"
        )
        conn.executemany(
            "INSERT INTO simple_translation VALUES (?, ?, ?)",
            [
                ("paard", "horse", 1.0),
                ("paren", "to mate | pairs", 1.0),
                ("fietsen", "to cycle", 1.0),
            ],
        )
        conn.commit()
    finally:
        conn.close()

    # Conservative F1 holds end-to-end in dictionary.lookup_with_headword too!
    assert lemmatizer.resolve_lemma("paarden", "nl").lemma == "paarden"
    assert dictionary.lookup_with_headword("paarden", "nl", "en") == ("", [])
    # Unambiguous inflection still resolves cleanly
    assert dictionary.lookup_with_headword("fietsten", "nl", "en") == ("fietsen", ["to cycle"])

    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, _on_err: on_ok(work()),
    )

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = _make_minimal_reading_app(window, store, progress)
        passage = tk.Text(window)
        passage.insert("1.0", "De paarden lopen in het veld.")
        passage.pack()

        def _drive_paarden(pop):
            assert pop._word_var.get() == "paarden"
            pop._translate_action()
            assert pop._word_var.get() == "paarden"
            assert pop._meaning_var.get() == ""
            pop._save_action()
            assert store.count() == 0
            assert pop._word_var.get() == "paarden"
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_paarden)
        app._open_word_popup(passage, "paarden", "1.3", "1.10", "1.5", 100, 100)

        # Dictionary returning a different headword after manual word selection:
        # BOTH Translate and Save refuse to silently adopt or fill its gloss.
        monkeypatch.setattr(
            dictionary,
            "lookup_with_headword",
            lambda q, s, n: ("paren", ["to mate"]),
        )

        def _drive_manual_mismatch(pop):
            pop._word_var.set("paarden")
            pop._translate_action()
            assert pop._word_var.get() == "paarden"
            assert pop._meaning_var.get() == ""
            assert "paren" in pop._result_label.cget("text")
            pop._save_action()
            assert store.count() == 0
            assert pop._word_var.get() == "paarden"
            assert pop._meaning_var.get() == ""
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_manual_mismatch)
        app._open_word_popup(passage, "paarden", "1.3", "1.10", "1.5", 100, 100)
    finally:
        window.destroy()


# ============================================================================
# B2. Inflight request lifecycle independent of widget destruction
# ============================================================================

def test_b2_inflight_cleanup_on_destroyed_popup_success_and_failure_and_reopen(
    monkeypatch, tmp_path, tk_root
):
    """Closing popup while AI refinement is pending suppresses UI callbacks (as real
    ui_common.run_async does), yet worker finally MUST release the inflight key on both
    success and failure without allowing duplicate concurrent calls or modifying new popups."""
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "en")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "uses_account_server", lambda: False)
    monkeypatch.setattr(config, "account_user_id", lambda: 0)
    monkeypatch.setattr(config, "account_token", lambda: "")
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: True)

    pending = []
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda widget, work, on_ok, on_err: pending.append((widget, work, on_ok, on_err)),
    )

    ai_calls = []
    ai_behavior = {"mode": "ok"}

    def _fake_ai(w, s="", **_kw):
        ai_calls.append((w, s))
        if ai_behavior["mode"] == "fail":
            raise RuntimeError("transient network failure")
        return {"lemma": "see", "meaning": "nhìn thấy", "part_of_speech": "verb", "note": ""}

    monkeypatch.setattr(ai_teacher, "lemmatize_word", _fake_ai)

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = _make_minimal_reading_app(window, store, progress)
        passage = tk.Text(window)
        passage.insert("1.0", "He saw a bird.")
        passage.pack()

        # 1. Start AI refine, close popup BEFORE worker runs (success path, callback suppressed)
        def _drive_open_and_close(pop):
            pop._ai_refine_action()
            assert len(pending) == 1
            assert len(app._get_ai_lemma_inflight()) == 1
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_open_and_close)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # While worker #1 is STILL running, reopening popup must NOT spawn a duplicate concurrent call!
        def _drive_reopen_while_inflight(pop):
            pop._ai_refine_action()
            assert len(pending) == 1  # deduplicated!
            # Now worker #1 finishes while popup #1 is destroyed (UI callback suppressed as in run_async)
            w1, work1, on_ok1, on_err1 = pending.pop(0)
            assert not w1.winfo_exists()
            result1 = work1()
            if w1.winfo_exists():
                on_ok1(result1)
            # Inflight MUST be released immediately by worker finally!
            assert len(app._get_ai_lemma_inflight()) == 0
            # Replacement popup #2 was NOT modified by stale popup #1!
            assert pop._word_var.get() == "saw"
            assert pop._meaning_var.get() == ""
            # Now a subsequent request on popup #2 succeeds cleanly!
            pop._ai_refine_action()
            assert len(pending) == 1
            w2, work2, on_ok2, _ = pending.pop(0)
            on_ok2(work2())
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "nhìn thấy"
            assert len(app._get_ai_lemma_inflight()) == 0
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_reopen_while_inflight)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
        assert len(ai_calls) == 2

        # 2. Failure path on destroyed popup also releases inflight cleanly
        app._get_ai_lemma_cache().clear()
        ai_behavior["mode"] = "fail"

        monkeypatch.setattr(window, "wait_window", _drive_open_and_close)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
        w_fail, work_fail, _ok_fail, on_err_fail = pending.pop(0)
        assert not w_fail.winfo_exists()
        with pytest.raises(RuntimeError, match="transient network failure"):
            work_fail()
        # Even though on_err_fail is suppressed on destroyed widget, inflight is clean!
        assert len(app._get_ai_lemma_inflight()) == 0

        # Subsequent request after failure recovers and succeeds!
        ai_behavior["mode"] = "ok"

        def _drive_recover_after_failure(pop):
            pop._ai_refine_action()
            assert len(pending) == 1
            _, work_ok, on_ok_ok, _ = pending.pop(0)
            on_ok_ok(work_ok())
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "nhìn thấy"
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_recover_after_failure)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
    finally:
        window.destroy()


# ============================================================================
# B3. Account-bound AI request dispatch, logout/switch & non-account mode
# ============================================================================

def test_b3_account_bound_dispatch_switch_logout_roundtrip_and_non_account(
    monkeypatch, tmp_path, tk_root
):
    """Verify every B3 scenario end-to-end through ReadingApp -> ai_teacher -> AIService -> account_client."""
    auth_state = {
        "uses_proxy": True,
        "uid": 101,
        "token": "secret-token-A",
        "epoch": 1,
        "gen": 1,
    }
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "en")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "uses_account_server", lambda: auth_state["uses_proxy"])
    monkeypatch.setattr(config, "account_user_id", lambda: auth_state["uid"])
    monkeypatch.setattr(config, "account_token", lambda: auth_state["token"])
    monkeypatch.setattr(config, "account_auth_epoch", lambda: auth_state["epoch"])
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: True)

    direct_provider_calls = []

    class _SpyDirectProvider:
        def lemmatize_word(self, request):
            direct_provider_calls.append(request)
            from ai.base import LemmatizeWordResult

            return LemmatizeWordResult(
                lemma="see", meaning="nhìn thấy (direct)", part_of_speech="verb", note=""
            )

    svc = AIService(provider=_SpyDirectProvider())
    monkeypatch.setattr("ai.service._service", svc)

    client_dispatches = []
    on_client_call = {"hook": None}

    def _fake_client_lemmatize(
        word,
        sentence="",
        *,
        language_code=None,
        native_language=None,
        token=None,
        auth_revalidator=None,
    ):
        if callable(auth_revalidator):
            auth_revalidator()
        client_dispatches.append((word, language_code, native_language, token))
        if callable(on_client_call["hook"]):
            on_client_call["hook"]()
        return {"lemma": "see", "meaning": "nhìn thấy", "part_of_speech": "verb", "note": ""}

    monkeypatch.setattr(account_client, "lemmatize_word", _fake_client_lemmatize)

    pending = []
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, on_err: pending.append((work, on_ok, on_err)),
    )

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = _make_minimal_reading_app(window, store, progress)
        app.account_generation_reader = lambda: auth_state["gen"]
        passage = tk.Text(window)
        passage.insert("1.0", "He saw a bird.")
        passage.pack()

        # 1. Account A schedules, then Account B becomes active BEFORE worker dispatch -> REFUSED!
        def _drive_switch_before_dispatch(pop):
            pop._ai_refine_action()
            assert len(pending) == 1
            auth_state["uid"] = 202
            auth_state["token"] = "secret-token-B"
            auth_state["epoch"] += 1
            auth_state["gen"] += 1
            work, on_ok, on_err = pending.pop(0)
            with pytest.raises(AIError) as exc_info:
                work()
            # Token must NEVER leak in error message or repr
            assert "secret-token-A" not in str(exc_info.value)
            assert "secret-token-B" not in str(exc_info.value)
            on_err(exc_info.value)
            assert client_dispatches == []
            assert direct_provider_calls == []
            assert len(app._get_ai_lemma_cache()) == 0
            assert len(app._get_ai_lemma_inflight()) == 0
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_switch_before_dispatch)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 2. Account logout before dispatch (even if OPENAI_API_KEY exists) -> NEVER falls back to direct provider!
        auth_state.update({"uses_proxy": True, "uid": 101, "token": "secret-token-A", "epoch": 10, "gen": 10})
        monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-dev-test-key-must-not-be-used")

        def _drive_logout_before_dispatch(pop):
            pop._ai_refine_action()
            assert len(pending) == 1
            auth_state["uses_proxy"] = False
            auth_state["uid"] = 0
            auth_state["token"] = ""
            auth_state["epoch"] += 1
            auth_state["gen"] += 1
            work, _on_ok, on_err = pending.pop(0)
            with pytest.raises(AIError) as exc_info:
                work()
            on_err(exc_info.value)
            assert client_dispatches == []
            assert direct_provider_calls == []
            assert len(app._get_ai_lemma_cache()) == 0
            assert len(app._get_ai_lemma_inflight()) == 0
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_logout_before_dispatch)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 3. Account switch WHILE request is running -> rejected after return, NOT cached, NOT applied
        auth_state.update({"uses_proxy": True, "uid": 101, "token": "secret-token-A", "epoch": 20, "gen": 20})

        def _switch_mid_flight():
            auth_state["uid"] = 202
            auth_state["token"] = "secret-token-B"
            auth_state["epoch"] += 1
            auth_state["gen"] += 1

        on_client_call["hook"] = _switch_mid_flight

        def _drive_switch_while_running(pop):
            pop._ai_refine_action()
            work, on_ok, on_err = pending.pop(0)
            with pytest.raises(AIError) as exc_info:
                work()
            on_err(exc_info.value)
            # Dispatched with Account A's bound token only; never Account B's token!
            assert client_dispatches == [("saw", "en", "vi", "secret-token-A")]
            assert len(app._get_ai_lemma_cache()) == 0
            assert pop._word_var.get() == "saw"
            assert pop._meaning_var.get() == ""
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_switch_while_running)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 4. Switch away and back (A -> B -> A) BEFORE callback completes -> MUST BE REJECTED!
        client_dispatches.clear()
        on_client_call["hook"] = None
        auth_state.update({"uses_proxy": True, "uid": 101, "token": "secret-token-A", "epoch": 30, "gen": 30})

        def _drive_switch_away_and_back(pop):
            pop._ai_refine_action()
            work, on_ok, _on_err = pending.pop(0)
            result = work()
            # Switch A -> B -> A before UI callback runs (epoch/generation bumped!)
            auth_state.update({"uid": 202, "token": "secret-token-B", "epoch": 31, "gen": 31})
            auth_state.update({"uid": 101, "token": "secret-token-A", "epoch": 32, "gen": 32})
            on_ok(result)
            assert pop._word_var.get() == "saw"
            assert pop._meaning_var.get() == ""
            assert len(app._get_ai_lemma_cache()) == 0
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_switch_away_and_back)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 5. Normal unchanged-account request -> succeeds, caches with hashed fingerprint (NO raw token!)
        client_dispatches.clear()
        auth_state.update({"uses_proxy": True, "uid": 101, "token": "secret-token-A", "epoch": 40, "gen": 40})

        def _drive_normal_account(pop):
            pop._ai_refine_action()
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert client_dispatches == [("saw", "en", "vi", "secret-token-A")]
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "nhìn thấy"
            assert len(app._get_ai_lemma_cache()) == 1
            for k in app._get_ai_lemma_cache().keys():
                assert "secret-token-A" not in repr(k)
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_normal_account)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 6. Explicit non-account provider behavior preserved cleanly
        client_dispatches.clear()
        direct_provider_calls.clear()
        auth_state.update({"uses_proxy": False, "uid": 0, "token": "", "epoch": 50, "gen": 50})

        def _drive_explicit_non_account(pop):
            pop._ai_refine_action()
            work, on_ok, _ = pending.pop(0)
            on_ok(work())
            assert client_dispatches == []
            assert len(direct_provider_calls) == 1
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "nhìn thấy (direct)"
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_explicit_non_account)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
    finally:
        window.destroy()


def test_b2_real_run_async_destroyed_widget_suppresses_callback_and_cleans_inflight(
    monkeypatch, tmp_path, tk_root
):
    """Exercise the REAL ui_common.run_async thread + Tk after() delivery on a destroyed popup."""
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "en")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "uses_account_server", lambda: False)
    monkeypatch.setattr(config, "account_user_id", lambda: 0)
    monkeypatch.setattr(config, "account_token", lambda: "")
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: True)

    worker_started = threading.Event()
    allow_worker_finish = threading.Event()
    worker_exited = threading.Event()

    def _blocking_ai(w, s="", **_kw):
        worker_started.set()
        allow_worker_finish.wait(timeout=5.0)
        try:
            return {"lemma": "see", "meaning": "nhìn thấy", "part_of_speech": "verb", "note": ""}
        finally:
            worker_exited.set()

    monkeypatch.setattr(ai_teacher, "lemmatize_word", _blocking_ai)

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
            assert worker_started.wait(timeout=3.0)
            assert len(app._get_ai_lemma_inflight()) == 1
            # Destroy popup while real worker thread is still blocked!
            pop._close_action()
            assert not pop.winfo_exists()

        monkeypatch.setattr(window, "wait_window", _drive)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # Unblock worker thread; real ui_common.run_async drops UI callback because pop is gone.
        allow_worker_finish.set()
        assert worker_exited.wait(timeout=3.0)

        # Poll briefly for worker's finally block to release inflight under lock
        import time

        deadline = time.monotonic() + 2.0
        while app._get_ai_lemma_inflight() and time.monotonic() < deadline:
            time.sleep(0.02)
        window.update()
        assert len(app._get_ai_lemma_inflight()) == 0
    finally:
        allow_worker_finish.set()
        window.destroy()


# ============================================================================
# C1. Preserve manually entered meanings during explicit AI refinement
# ============================================================================

def test_c1_preserve_manual_meaning_on_same_and_changed_lemma_with_explicit_accept(
    monkeypatch, tmp_path, tk_root
):
    """Pressing AI Refine must never silently discard a manually entered meaning.
    Tests:
    - Same lemma with different AI meaning;
    - Changed lemma with different AI meaning;
    - Explicit acceptance (and invalidation after subsequent manual edit);
    - Seamless replacement when only empty or auto-generated meaning exists.
    """
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "en")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "uses_account_server", lambda: False)
    monkeypatch.setattr(config, "account_user_id", lambda: 0)
    monkeypatch.setattr(config, "account_token", lambda: "")
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: True)
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, _on_err: on_ok(work()),
    )

    ai_reply = {
        "data": {
            "lemma": "saw",
            "meaning": "cái cưa (AI)",
            "part_of_speech": "noun",
            "note": "noun sense",
        }
    }
    monkeypatch.setattr(ai_teacher, "lemmatize_word", lambda w, s="", **_kw: ai_reply["data"])
    monkeypatch.setattr(
        dictionary,
        "lookup_with_headword",
        lambda q, s, n: ("saw", ["auto dict gloss"]),
    )

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = _make_minimal_reading_app(window, store, progress)
        passage = tk.Text(window)
        passage.insert("1.0", "He saw a bird.")
        passage.pack()

        # 1. Same lemma with a different AI-proposed meaning -> preserves manual meaning
        def _drive_same_lemma_manual(pop):
            pop._meaning_var.set("a cutting tool")
            pop._ai_refine_action()
            assert pop._word_var.get() == "saw"
            assert pop._meaning_var.get() == "a cutting tool"
            # Editing meaning invalidates staged AI suggestion
            pop._meaning_var.set("my edited cutting tool")
            assert pop._apply_ai_suggestion_action() is False
            assert pop._meaning_var.get() == "my edited cutting tool"
            # Re-requesting AI (from cache) stages again; explicit acceptance applies it
            pop._ai_refine_action()
            assert pop._meaning_var.get() == "my edited cutting tool"
            assert pop._apply_ai_suggestion_action() is True
            assert pop._word_var.get() == "saw"
            assert pop._meaning_var.get() == "cái cưa (AI)"
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_same_lemma_manual)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 2. Changed lemma with a different AI-proposed meaning -> preserves BOTH word & manual meaning
        app._get_ai_lemma_cache().clear()
        ai_reply["data"] = {
            "lemma": "see",
            "meaning": "to see",
            "part_of_speech": "verb",
            "note": "past of see",
        }

        def _drive_changed_lemma_manual(pop):
            pop._meaning_var.set("a cutting tool")
            pop._ai_refine_action()
            # Manual entry untouched before explicit acceptance!
            assert pop._word_var.get() == "saw"
            assert pop._meaning_var.get() == "a cutting tool"
            # Explicit acceptance applies the (see, to see) pair atomically with auto provenance
            assert pop._apply_ai_suggestion_action() is True
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "to see"
            # Accepting twice is a safe no-op
            assert pop._apply_ai_suggestion_action() is False
            # Subsequent word edit clears the newly adopted auto meaning (B1 preserved!)
            pop._word_var.set("bird")
            assert pop._meaning_var.get() == ""
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_changed_lemma_manual)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)

        # 3. Existing auto-generated meaning (not manual) still updates seamlessly via AI Refine
        def _drive_auto_meaning_seamless(pop):
            pop._translate_action()
            assert pop._meaning_var.get() == "auto dict gloss"
            pop._ai_refine_action()
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "to see"
            pop._close_action()

        monkeypatch.setattr(window, "wait_window", _drive_auto_meaning_seamless)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
    finally:
        window.destroy()


# ============================================================================
# C2. Authoritative authentication context over routing in AIService
# ============================================================================

def test_c2_bound_account_proxy_context_never_falls_through_to_direct_provider(monkeypatch):
    from ai.base import LemmatizeAuthContext, LemmatizeWordResult

    direct_calls = []
    http_calls = []

    class _DirectSentinel:
        def lemmatize_word(self, req):
            direct_calls.append(req)
            return LemmatizeWordResult(lemma="see", meaning="direct")

    monkeypatch.setattr(
        account_client,
        "lemmatize_word",
        lambda word, sentence="", **kwargs: (
            http_calls.append((word, sentence, kwargs))
            or {"lemma": "see", "meaning": "proxy", "part_of_speech": "verb", "note": ""}
        ),
    )

    auth_epoch = config.account_auth_epoch()
    monkeypatch.setattr(config, "uses_account_server", lambda: True)
    monkeypatch.setattr(config, "account_user_id", lambda: 7)
    monkeypatch.setattr(config, "account_token", lambda: "bound-secret-token")

    svc = AIService(provider=_DirectSentinel())
    bound_proxy_ctx = LemmatizeAuthContext(
        use_account_proxy=True,
        user_id=7,
        token="bound-secret-token",
        auth_epoch=auth_epoch,
        account_generation=0,
    )
    en_profile = languages.resolve_language("en").as_profile(include_code=True)

    # 1. Bound proxy auth + conflicting profile -> MUST raise safe AIError (0 direct, 0 HTTP)
    with pytest.raises(AIError) as exc1:
        svc.lemmatize_word("saw", "He saw a bird.", profile=en_profile, auth_context=bound_proxy_ctx)
    assert "bound-secret-token" not in str(exc1.value)
    assert direct_calls == []
    assert http_calls == []

    # 2. Bound proxy auth + use_account_proxy=False -> MUST raise safe AIError (0 direct, 0 HTTP)
    with pytest.raises(AIError) as exc2:
        svc.lemmatize_word(
            "saw",
            "He saw a bird.",
            language_code="en",
            native_code="vi",
            use_account_proxy=False,
            auth_context=bound_proxy_ctx,
        )
    assert "bound-secret-token" not in str(exc2.value)
    assert direct_calls == []
    assert http_calls == []

    # 3. Bound proxy auth + consistent args -> dispatches via HTTP proxy with bound token only
    res_proxy = svc.lemmatize_word(
        "saw",
        "He saw a bird.",
        language_code="en",
        native_code="vi",
        auth_context=bound_proxy_ctx,
    )
    assert res_proxy.lemma == "see"
    assert res_proxy.meaning == "proxy"
    assert direct_calls == []
    assert len(http_calls) == 1
    assert http_calls[0][2]["token"] == "bound-secret-token"

    # 4. Legitimate server-side call (no bound proxy auth_context, explicit profile) -> direct provider
    res_server = svc.lemmatize_word("saw", "He saw a bird.", profile=en_profile)
    assert res_server.lemma == "see"
    assert res_server.meaning == "direct"
    assert len(direct_calls) == 1
    assert len(http_calls) == 1

    # 5. Legitimate explicitly configured non-account provider call -> direct provider
    monkeypatch.setattr(config, "uses_account_server", lambda: False)
    non_account_ctx = LemmatizeAuthContext(
        use_account_proxy=False,
        user_id=0,
        token="",
        auth_epoch=auth_epoch,
        account_generation=0,
    )
    res_non_acct = svc.lemmatize_word(
        "saw",
        "He saw a bird.",
        language_code="en",
        native_code="vi",
        auth_context=non_account_ctx,
    )
    assert res_non_acct.lemma == "see"
    assert res_non_acct.meaning == "direct"
    assert len(direct_calls) == 2
    assert len(http_calls) == 1


# ============================================================================
# VPS Production Hardening: Persistent Quota, Global Cap, Fail-Closed & Caddy
# ============================================================================

def test_vps_persistent_lemmatize_quota_survives_restart_and_enforces_daily_global_caps(tmp_path):
    import lemmatize_quota

    db_file = tmp_path / "lemmatize_quota.db"
    t0 = 1_766_000_000.0  # fixed UTC day

    # Instance 1: consume 2 of 2 per-minute window & 2 of 3 per-user daily quota
    g1 = lemmatize_quota.PersistentLemmatizeGuard(
        db_path=str(db_file),
        max_per_window=2,
        window_seconds=60.0,
        max_per_user_day=3,
        max_global_day=4,
        max_concurrent_per_user=2,
        max_concurrent_global=4,
    )
    ok1, st1, _ = g1.try_acquire(10, now=t0)
    assert (ok1, st1) == (True, 200)
    g1.release(10)
    ok2, st2, _ = g1.try_acquire(10, now=t0 + 5)
    assert (ok2, st2) == (True, 200)
    g1.release(10)

    # Simulate service restart -> brand new instance reading same SQLite file!
    g2 = lemmatize_quota.PersistentLemmatizeGuard(
        db_path=str(db_file),
        max_per_window=2,
        window_seconds=60.0,
        max_per_user_day=3,
        max_global_day=4,
        max_concurrent_per_user=2,
        max_concurrent_global=4,
    )
    # Still within 60s window -> 3rd hit for user 10 blocked with 429!
    ok3, st3, _ = g2.try_acquire(10, now=t0 + 10)
    assert (ok3, st3) == (False, 429)

    # After 61s window rolls over -> user 10 gets 3rd daily hit, then 4th daily hit blocked!
    ok4, st4, _ = g2.try_acquire(10, now=t0 + 61)
    assert (ok4, st4) == (True, 200)
    g2.release(10)
    ok5, st5, _ = g2.try_acquire(10, now=t0 + 122)
    assert (ok5, st5) == (False, 429)

    # User 20 consumes the 4th global daily hit -> global cap reached -> User 30 gets 429!
    ok6, st6, _ = g2.try_acquire(20, now=t0 + 123)
    assert (ok6, st6) == (True, 200)
    g2.release(20)
    ok7, st7, _ = g2.try_acquire(30, now=t0 + 124)
    assert (ok7, st7) == (False, 429)

    # Fail-closed (503) when DB path is an existing directory (cannot open SQLite file)
    bad_dir = tmp_path / "not_a_file"
    bad_dir.mkdir()
    g_bad = lemmatize_quota.PersistentLemmatizeGuard(db_path=str(bad_dir))
    ok_bad, st_bad, _ = g_bad.try_acquire(10, now=t0)
    assert (ok_bad, st_bad) == (False, 503)


def test_vps_caddyfile_has_edge_timeouts_body_cap_and_security_headers():
    from pathlib import Path

    caddy = (Path(__file__).resolve().parents[1] / "deploy" / "hetzner" / "Caddyfile").read_text(
        encoding="utf-8"
    )
    assert "read_body" in caddy
    assert "read_header" in caddy
    assert "max_size 80KB" in caddy
    assert "response_header_timeout" in caddy
    assert "X-Content-Type-Options" in caddy
    assert "reverse_proxy 127.0.0.1:8765" in caddy
