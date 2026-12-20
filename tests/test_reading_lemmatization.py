"""Tests for hybrid offline + optional context-AI lemmatization in Reading word saving."""

from __future__ import annotations

import sqlite3
import tkinter as tk

import pytest

import config
import dictionary
import lemmatizer
import reading_app
import ui_common
from progress import Progress
from vocab_store import VocabStore
from vocabulary_model import entry_example


# ============================================================================
# 1. Dutch (nl) irregulars, morphology, dict oracle, and anti-overstemming
# ============================================================================

@pytest.mark.parametrize(
    "surface,expected",
    [
        ("ging", "gaan"),
        ("gingen", "gaan"),
        ("gegaan", "gaan"),
        ("liep", "lopen"),
        ("gelopen", "lopen"),
        ("was", "zijn"),
        ("waren", "zijn"),
        ("geweest", "zijn"),
        ("had", "hebben"),
        ("gehad", "hebben"),
        ("kocht", "kopen"),
        ("gekocht", "kopen"),
        ("schreef", "schrijven"),
        ("geschreven", "schrijven"),
        ("kinderen", "kind"),
        ("steden", "stad"),
        ("huizen", "huis"),
        ("brieven", "brief"),
        ("beter", "goed"),
        ("beste", "goed"),
    ],
)
def test_dutch_irregular_lemmatization_offline(surface, expected):
    res = lemmatizer.resolve_lemma(surface, "nl", headword_exists=lambda _w, _l: False)
    assert res.lemma == expected
    assert res.source == "irregular"
    assert res.changed is True


@pytest.mark.parametrize(
    "surface,expected",
    [
        ("fietsten", "fietsen"),
        ("werkte", "werken"),
        ("gewerkt", "werken"),
        ("maakte", "maken"),
        ("gemaakt", "maken"),
        ("leefde", "leven"),
        ("gereisd", "reizen"),
    ],
)
def test_dutch_high_confidence_morphology_without_dict(surface, expected):
    res = lemmatizer.resolve_lemma(surface, "nl", headword_exists=lambda _w, _l: False)
    assert res.lemma == expected
    assert res.source == "morphology"
    assert res.changed is True


@pytest.mark.parametrize(
    "surface,expected,known",
    [
        ("boeken", "boek", {"boek"}),
        ("tafels", "tafel", {"tafel"}),
        ("huisje", "huis", {"huis"}),
        ("grote", "groot", {"groot"}),
        ("werkt", "werken", {"werken"}),
        ("speelde", "spelen", {"spelen"}),
    ],
)
def test_dutch_dictionary_verified_candidates(surface, expected, known):
    res = lemmatizer.resolve_lemma(
        surface, "nl", headword_exists=lambda w, _l: w in known
    )
    assert res.lemma == expected
    assert res.source == "dictionary"
    assert res.changed is True


@pytest.mark.parametrize("base_word", ["huis", "fiets", "morgen", "samen", "gewoon", "werken"])
def test_dutch_base_words_not_corrupted(base_word):
    res = lemmatizer.resolve_lemma(base_word, "nl", headword_exists=lambda _w, _l: False)
    assert res.lemma == base_word
    assert res.changed is False


# ============================================================================
# 2. English (en) & multilingual lemmatization + anti-overstemming
# ============================================================================

@pytest.mark.parametrize(
    "lang,surface,expected",
    [
        ("en", "went", "go"),
        ("en", "children", "child"),
        ("en", "better", "good"),
        ("en", "written", "write"),
        ("en", "studies", "study"),
        ("en", "studied", "study"),
        ("en", "running", "run"),
        ("en", "stopped", "stop"),
        ("en", "watches", "watch"),
        ("de", "war", "sein"),
        ("de", "ging", "gehen"),
        ("de", "gemacht", "machen"),
        ("fr", "suis", "être"),
        ("fr", "allé", "aller"),
        ("fr", "l'homme", "homme"),
        ("es", "fui", "ser"),
        ("es", "hizo", "hacer"),
        ("es", "hablando", "hablar"),
        ("it", "sono", "essere"),
        ("pt", "fui", "ser"),
    ],
)
def test_multilingual_lemmatization(lang, surface, expected):
    res = lemmatizer.resolve_lemma(surface, lang, headword_exists=lambda _w, _l: False)
    assert res.lemma == expected


def test_english_dict_verified_silent_e_and_anti_overstemming():
    res = lemmatizer.resolve_lemma(
        "making", "en", headword_exists=lambda w, _l: w in {"make"}
    )
    assert res.lemma == "make"
    assert res.source == "dictionary"

    for base in ("morning", "king", "ring", "bring", "red", "bed", "bus", "glass"):
        kept = lemmatizer.resolve_lemma(base, "en", headword_exists=lambda _w, _l: False)
        assert kept.lemma == base
        assert kept.changed is False


# ============================================================================
# 3. Dictionary SQLite integration (has_headword + lookup_with_headword)
# ============================================================================

def test_dictionary_headword_lookup_with_wikdict_sqlite(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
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
                ("fietsen", "to cycle | to bike", 1.0),
                ("gaan", "to go", 1.0),
                ("boek", "book", 1.0),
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

    head2, gloss2 = dictionary.lookup_with_headword("ging", "nl", "en")
    assert head2 == "gaan"
    assert "to go" in gloss2

    # resolve_lemma uses dictionary.has_headword automatically when oracle is omitted.
    sugg = lemmatizer.resolve_lemma("boeken", "nl")
    assert sugg.lemma == "boek"
    assert sugg.source == "dictionary"


# ============================================================================
# 4. Optional contextual AI resolver hook + safe fallback on malformed/error
# ============================================================================

def test_optional_ai_resolver_and_safe_fallback():
    seen = []

    def _good_ai(surface, sentence, lang, native):
        seen.append((surface, sentence, lang, native))
        return {
            "lemma": "see",
            "meaning": "nhìn thấy",
            "part_of_speech": "verb",
            "note": "past tense of see",
        }

    res = lemmatizer.resolve_lemma(
        "saw",
        "en",
        sentence="He saw a bird in the tree.",
        native_code="vi",
        headword_exists=lambda _w, _l: False,
        ai_resolver=_good_ai,
    )
    assert res.lemma == "see"
    assert res.source == "ai_context"
    assert res.meaning_hint == "nhìn thấy"
    assert res.part_of_speech == "verb"
    assert len(seen) == 1

    # Malformed AI payload falls back safely to offline irregular table.
    bad_payloads = [
        None,
        "not-a-dict",
        {"lemma": ""},
        {"lemma": "this is way too many words to be a lemma"},
        {"lemma": "bad\nline"},
        {"lemma": "..."},
    ]
    for bad in bad_payloads:
        fb = lemmatizer.resolve_lemma(
            "went",
            "en",
            headword_exists=lambda _w, _l: False,
            ai_resolver=lambda *_a, p=bad: p,
        )
        assert fb.lemma == "go"
        assert fb.source == "irregular"

    # Raising AI resolver falls back safely offline.
    fb_err = lemmatizer.resolve_lemma(
        "ging",
        "nl",
        headword_exists=lambda _w, _l: False,
        ai_resolver=lambda *_a: (_ for _ in ()).throw(RuntimeError("offline")),
    )
    assert fb_err.lemma == "gaan"
    assert fb_err.source == "irregular"


# ============================================================================
# 5. Smart duplicate check & existing citation-form reuse
# ============================================================================

def test_existing_vocab_article_aware_duplicate_and_citation_reuse(tmp_path):
    store = VocabStore(str(tmp_path / "vocab.json"))
    store.add("het kind", "đứa trẻ")
    store.add("de fiets", "xe đạp")

    assert lemmatizer.find_existing_vocab_entry(store, "kind", "nl") is not None
    assert lemmatizer.find_existing_vocab_entry(store, "fiets", "nl") is not None
    assert lemmatizer.find_existing_vocab_entry(store, "boek", "nl") is None

    sugg = lemmatizer.resolve_lemma(
        "kinderen",
        "nl",
        existing_words=[e["word"] for e in store.all()],
        headword_exists=lambda _w, _l: False,
    )
    assert sugg.lemma == "het kind"


# ============================================================================
# 6. End-to-end ReadingApp._open_word_popup UI + ScreenGuard safety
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


def test_reading_word_popup_saves_lemma_with_example_and_keeps_screenguard_unpaused(
    monkeypatch, tmp_path, tk_root
):
    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "nl")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "LOCK_SCREEN", False)
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)

    # Synchronous async helper so lookup -> save executes deterministically.
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, _on_err: on_ok(work()),
    )
    lookup_queries = []

    def _fake_lookup(query, source, native):
        lookup_queries.append((query, source, native))
        if query == "fietsen":
            return "fietsen", ["đạp xe"]
        return "", []

    monkeypatch.setattr(dictionary, "lookup_with_headword", _fake_lookup)

    store = VocabStore(str(tmp_path / "vocab.json"))
    store.add("het kind", "đứa trẻ")
    progress = Progress(str(tmp_path / "progress.json"))

    window = tk.Toplevel(tk_root)
    try:
        # Build minimal ReadingApp instance without launching network reading generation.
        app = reading_app.ReadingApp.__new__(reading_app.ReadingApp)
        app.window = window
        app.store = store
        app.progress = progress
        app._word_popup = None

        pause_calls = []

        class _GuardSpy:
            def pause_enforcement(self):
                pause_calls.append("pause")

            def resume_enforcement(self, **_kw):
                pause_calls.append("resume")

        app.guard = _GuardSpy()

        passage = tk.Text(window)
        passage.insert("1.0", "Wij fietsten gisteren naar het park. De kinderen speelden buiten.")
        passage.pack()

        # Intercept wait_window so the popup stays inspectable and we drive real callbacks.
        captured_pop = {}

        def _drive_popup_fietsten(pop):
            captured_pop["pop"] = pop
            # Must be in-window Frame overlay, NOT Toplevel, and ScreenGuard never paused.
            assert isinstance(pop, tk.Frame)
            assert not isinstance(pop, tk.Toplevel)
            assert pause_calls == []
            assert pop._suggestion.lemma == "fietsen"
            assert pop._word_var.get() == "fietsen"

            # Toggle back to surface form and back to base form.
            assert callable(pop._toggle_word_form)
            pop._toggle_word_form()
            assert pop._word_var.get() == "fietsten"
            pop._toggle_word_form()
            assert pop._word_var.get() == "fietsen"

            # Save with empty meaning -> looks up "fietsen" (the lemma!) and saves with example sentence!
            pop._save_action()
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_popup_fietsten)
        app._open_word_popup(passage, "fietsten", "1.4", "1.12", "1.6", 100, 100)

        assert lookup_queries == [("fietsen", "nl", "vi")]
        idx = store.index_of("fietsen")
        assert idx is not None
        saved_entry = store.get(idx)
        assert saved_entry["word"] == "fietsen"
        assert saved_entry["meaning"] == "đạp xe"
        assert entry_example(saved_entry) == "Wij fietsten gisteren naar het park."
        assert store.index_of("fietsten") is None

        # Clicking "kinderen" when "het kind" already exists must NOT create a duplicate.
        count_before = store.count()

        def _drive_popup_kinderen(pop):
            assert pop._word_var.get() == "het kind"
            pop._meaning_var.set("trẻ em")
            pop._save_action()
            assert "het kind" in pop._result_label.cget("text")
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_popup_kinderen)
        app._open_word_popup(passage, "kinderen", "1.40", "1.48", "1.42", 100, 100)
        assert store.count() == count_before
        assert pause_calls == []
    finally:
        try:
            window.destroy()
        except tk.TclError:
            pass


# ============================================================================
# 7. Server endpoint /api/lemmatize + account_client + AIService + OpenAIProvider
# ============================================================================

def test_sanitize_lemmatize_ai_payload_and_openai_provider(monkeypatch):
    from ai.base import AIError, LemmatizeWordRequest, sanitize_lemmatize_ai_payload
    from ai.openai_provider import OpenAIProvider
    import languages

    # Valid payload
    ok = sanitize_lemmatize_ai_payload(
        {
            "lemma": "het kind",
            "meaning": "đứa trẻ",
            "part_of_speech": "Noun",
            "note": "số nhiều của kind",
        },
        fallback_word="kinderen",
    )
    assert ok.lemma == "het kind"
    assert ok.meaning == "đứa trẻ"
    assert ok.part_of_speech == "noun"
    assert ok.note == "số nhiều của kind"

    # Malformed lemma falls back to fallback_word; unknown POS becomes ""
    fb = sanitize_lemmatize_ai_payload(
        {"lemma": "bad\nmultiline", "part_of_speech": "not-a-pos"},
        fallback_word="kinderen",
    )
    assert fb.lemma == "kinderen"
    assert fb.part_of_speech == ""

    # Non-dict raises AIError
    with pytest.raises(AIError):
        sanitize_lemmatize_ai_payload("invalid", fallback_word="kinderen")

    # OpenAIProvider.lemmatize_word calls _chat_json and sanitizes result
    provider = OpenAIProvider()
    captured = {}

    def _fake_chat_json(system_prompt, user_prompt, temperature=0.2):
        captured["system"] = system_prompt
        captured["user"] = user_prompt
        captured["temperature"] = temperature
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
    assert "Ik bel je morgen op." in captured["user"]
    assert captured["temperature"] == 0.1


def test_account_server_lemmatize_endpoint_and_client_roundtrip(monkeypatch, tmp_path):
    import threading
    from http.server import ThreadingHTTPServer
    import account_client
    import account_server
    import account_store
    import ai_teacher

    accounts_dir = tmp_path / "accounts"
    accounts_dir.mkdir(parents=True, exist_ok=True)
    folder = str(accounts_dir)
    account_store.add_user("tester", "StrongPass123!", folder=folder)
    token = account_store.login("tester", "StrongPass123!", folder=folder)
    assert token

    orig_user_for_token = account_store.user_for_token
    monkeypatch.setattr(
        account_store,
        "user_for_token",
        lambda token_value, folder_arg=None: orig_user_for_token(
            token_value, folder=folder
        ),
    )

    ai_calls = []

    def _fake_ai_lemmatize(word, sentence="", profile=None, native_label=None):
        ai_calls.append((word, sentence, (profile or {}).get("code"), native_label))
        return {
            "lemma": "het huis",
            "meaning": "ngôi nhà",
            "part_of_speech": "noun",
            "note": "số nhiều của huis",
        }

    monkeypatch.setattr(ai_teacher, "lemmatize_word", _fake_ai_lemmatize)

    server = ThreadingHTTPServer(("127.0.0.1", 0), account_server.Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setattr(config, "ACCOUNT_SERVER_URL", f"http://127.0.0.1:{port}")
    monkeypatch.setattr(config, "ACCOUNT_TOKEN", token)
    monkeypatch.setattr(config, "active_code", lambda: "nl")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    try:
        # Authenticated roundtrip via account_client.lemmatize_word -> /api/lemmatize
        data = account_client.lemmatize_word(
            "huizen", "De huizen in deze straat zijn oud."
        )
        assert data == {
            "lemma": "het huis",
            "meaning": "ngôi nhà",
            "part_of_speech": "noun",
            "note": "số nhiều của huis",
        }
        assert ai_calls == [
            ("huizen", "De huizen in deze straat zijn oud.", "nl", "Tiếng Việt")
        ]

        # Empty word rejected with 400 -> AccountError
        with pytest.raises(account_client.AccountError):
            account_client.lemmatize_word("   ", "Some sentence.")

        # Unauthenticated request rejected with 401 -> SessionExpired
        monkeypatch.setattr(config, "ACCOUNT_TOKEN", "bad-token")
        with pytest.raises(account_client.SessionExpired):
            account_client.lemmatize_word("huizen", "De huizen zijn oud.")
    finally:
        server.shutdown()
        server.server_close()


def test_reading_popup_async_ai_refinement_and_user_edit_protection(
    monkeypatch, tmp_path, tk_root
):
    import ai_teacher

    monkeypatch.setattr(config, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(config, "active_code", lambda: "en")
    monkeypatch.setattr(config, "native_code", lambda: "vi")
    monkeypatch.setattr(config, "LOCK_SCREEN", False)
    monkeypatch.setattr(dictionary, "has_headword", lambda _w, _l: False)
    monkeypatch.setattr(ai_teacher, "is_configured", lambda: True)

    pending_callbacks = []

    def _capture_async(_w, work, on_ok, on_err):
        pending_callbacks.append((work, on_ok, on_err))

    monkeypatch.setattr(ui_common, "run_async", _capture_async)
    monkeypatch.setattr(
        ai_teacher,
        "lemmatize_word",
        lambda word, sentence="": {
            "lemma": "see",
            "meaning": "nhìn thấy",
            "part_of_speech": "verb",
            "note": "quá khứ của see",
        },
    )

    store = VocabStore(str(tmp_path / "vocab.json"))
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = reading_app.ReadingApp.__new__(reading_app.ReadingApp)
        app.window = window
        app.store = store
        app.progress = progress
        app._word_popup = None

        passage = tk.Text(window)
        passage.insert("1.0", "He saw a bird in the garden.")
        passage.pack()

        # Case 1: User hasn't edited -> AI updates lemma & meaning cleanly.
        def _drive_ai_apply(pop):
            assert pop._word_var.get() == "saw"  # Offline leaves ambiguous 'saw' untouched
            assert len(pending_callbacks) == 1
            work, on_ok, _on_err = pending_callbacks.pop(0)
            on_ok(work())
            assert pop._word_var.get() == "see"
            assert pop._meaning_var.get() == "nhìn thấy"
            assert callable(pop._toggle_word_form)
            pop._save_action()
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_ai_apply)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
        assert store.index_of("see") is not None
        assert store.get(store.index_of("see"))["meaning"] == "nhìn thấy"

        # Case 2: User edits word before AI returns -> late AI must NOT overwrite user's edit!
        def _drive_user_edit_wins(pop):
            assert len(pending_callbacks) == 1
            pop._user_edited["word"] = True
            pop._word_var.set("the saw")
            pop._user_edited["meaning"] = True
            pop._meaning_var.set("cái cưa")
            work, on_ok, _on_err = pending_callbacks.pop(0)
            on_ok(work())
            assert pop._word_var.get() == "the saw"
            assert pop._meaning_var.get() == "cái cưa"
            pop._save_action()
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_user_edit_wins)
        app._open_word_popup(passage, "saw", "1.3", "1.6", "1.4", 100, 100)
        assert store.index_of("the saw") is not None
        assert store.get(store.index_of("the saw"))["meaning"] == "cái cưa"

        # Case 3: AI raises (e.g. HTTP 404 before server deploy) -> fails silently, keeps offline form!
        monkeypatch.setattr(
            ai_teacher,
            "lemmatize_word",
            lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("404 not deployed yet")),
        )

        def _drive_ai_error_silent(pop):
            assert len(pending_callbacks) == 1
            work, on_ok, on_err = pending_callbacks.pop(0)
            try:
                on_ok(work())
            except Exception as exc:
                on_err(exc)
            assert pop._word_var.get() == "bird"
            assert pop._result_label.cget("text") == ""
            pop.destroy()

        monkeypatch.setattr(window, "wait_window", _drive_ai_error_silent)
        app._open_word_popup(passage, "bird", "1.9", "1.13", "1.10", 100, 100)
    finally:
        try:
            window.destroy()
        except tk.TclError:
            pass
