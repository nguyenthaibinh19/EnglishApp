"""GPT-6 Luna OpenAI provider migration tests — offline/mocked, zero live network."""

from __future__ import annotations

import json
import threading
import types
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

import account_server
import account_store
import config
import languages
from ai.base import (
    AIError,
    GradeRequest,
    LemmatizeWordRequest,
    ListeningRequest,
    ReadingRequest,
    VocabularyEnrichmentAIRequest,
)
from ai.openai_provider import (
    DEFAULT_OPENAI_MODEL,
    OpenAIProvider,
    is_gpt6_luna_model,
    is_reasoning_model,
)
from ai.service import AIService, set_service

ROOT = Path(__file__).resolve().parents[1]


def _make_fake_response(
    content=None,
    *,
    finish_reason: str = "stop",
    refusal: str = "",
    model: str = "gpt-6-luna",
    prompt_tokens: int = 120,
    completion_tokens: int = 45,
    reasoning_tokens: int = 0,
    empty_choices: bool = False,
):
    if empty_choices:
        choices = []
    else:
        message = types.SimpleNamespace(content=content, refusal=refusal or None)
        choices = [types.SimpleNamespace(message=message, finish_reason=finish_reason)]
    usage = types.SimpleNamespace(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
        completion_tokens_details=types.SimpleNamespace(reasoning_tokens=reasoning_tokens),
    )
    return types.SimpleNamespace(choices=choices, model=model, usage=usage)


class _RecordingOpenAIClient:
    def __init__(self, handler):
        self.calls: list[dict] = []
        self._handler = handler
        self.chat = types.SimpleNamespace(
            completions=types.SimpleNamespace(create=self._create)
        )

    def _create(self, **kwargs):
        self.calls.append(dict(kwargs))
        return self._handler(kwargs)


def _attach_fake_client(provider: OpenAIProvider, handler) -> _RecordingOpenAIClient:
    client = _RecordingOpenAIClient(handler)
    provider._client = client
    return client


def test_default_model_configuration_is_gpt6_luna(monkeypatch):
    assert config.DEFAULT_OPENAI_MODEL == "gpt-6-luna"
    assert DEFAULT_OPENAI_MODEL == "gpt-6-luna"
    assert is_reasoning_model("gpt-6-luna") is True
    assert is_gpt6_luna_model("gpt-6-luna") is True
    assert is_gpt6_luna_model("openai/gpt-6-luna-2026-10-01") is True
    assert is_reasoning_model("gpt-4o-mini") is False
    assert is_gpt6_luna_model("gpt-4o-mini") is False

    monkeypatch.setattr(config, "OPENAI_MODEL", "")
    assert OpenAIProvider()._model_name() == "gpt-6-luna"

    server_env = (ROOT / "deploy" / "hetzner" / "server.env.example").read_text(encoding="utf-8")
    dev_env = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "OPENAI_MODEL=gpt-6-luna" in server_env
    assert "OPENAI_MODEL=gpt-6-luna" in dev_env


def test_gpt6_luna_request_payload_across_all_five_use_cases(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setattr(config, "OPENAI_REASONING_EFFORT", "")
    monkeypatch.setattr(config, "OPENAI_BASE_URL", None)

    responses = {
        "grade": json.dumps(
            {
                "is_correct_usage": True,
                "score": 0.95,
                "feedback_vi": "Câu tự nhiên và đúng ngữ pháp.",
                "corrected_sentence": "Ik heb een nieuwe fiets.",
                "suggested_sentence": "Ik ga met de fiets naar school.",
            }
        ),
        "reading": json.dumps(
            {
                "title": "Een dag op de fiets",
                "level": "A2",
                "passage": "Ik pak elke ochtend mijn fiets naar het werk.",
                "translation_vi": "Mỗi sáng tôi đi làm bằng xe đạp.",
                "glossary": [{"word": "de fiets", "vi": "xe đạp"}],
                "question_groups": [
                    {
                        "type": "multiple_choice_single",
                        "instructions": "Chọn đáp án đúng.",
                        "questions": [
                            {
                                "number": 1,
                                "prompt": "Hoe gaat de schrijver naar het werk?",
                                "options": [
                                    {"key": "A", "text": "Met de fiets"},
                                    {"key": "B", "text": "Met de trein"},
                                ],
                                "answer": "A",
                                "explanation_vi": "Trong bài ghi đi bằng xe đạp.",
                            }
                        ],
                    }
                ],
            }
        ),
        "listening": json.dumps(
            {
                "text": "De trein vertrekt om negen uur.",
                "question": "Hoe laat vertrekt de trein?",
                "answer": "om negen uur",
                "alternatives": ["negen uur"],
                "meaning": "Tàu khởi hành lúc chín giờ.",
            }
        ),
        "enrich": json.dumps(
            {
                "part_of_speech": "noun",
                "forms": {"plural": "fietsen"},
                "examples": [{"text": "Mijn fiets is blauw.", "meaning": "Xe đạp của tôi màu xanh."}],
            }
        ),
        "lemmatize": json.dumps(
            {
                "lemma": "opbellen",
                "meaning": "gọi điện thoại",
                "part_of_speech": "verb",
                "note": "động từ tách được",
            }
        ),
    }
    order = ["grade", "reading", "listening", "enrich", "lemmatize"]
    idx = {"n": 0}

    def _handler(kwargs):
        key = order[idx["n"]]
        idx["n"] += 1
        return _make_fake_response(responses[key], model="gpt-6-luna")

    provider = OpenAIProvider(api_key="sk-test-valid-placeholder-key-123456")
    client = _attach_fake_client(provider, _handler)
    dutch = languages.resolve_language("nl")

    grade = provider.grade_answer(
        GradeRequest(
            target_word="fiets",
            user_sentence="Ik heb een nieuwe fiets.",
            meaning="xe đạp",
            study_language=dutch,
            native_label="Tiếng Việt",
            level="A2",
        )
    )
    assert grade.is_correct_usage is True

    reading = provider.generate_reading(
        ReadingRequest(
            entries=[{"word": "fiets", "meaning": "xe đạp"}],
            study_language=dutch,
            native_label="Tiếng Việt",
            level="A2",
            passage_words=120,
        )
    )
    assert reading["source"] == "ai"

    listening = provider.generate_listening(
        ListeningRequest(
            entries=({"word": "trein", "meaning": "tàu hỏa"},),
            study_language=dutch,
            native_label="Tiếng Việt",
            native_code="vi",
            level="A2",
        )
    )
    assert listening.answer == "om negen uur"

    enriched = provider.enrich_vocabulary(
        VocabularyEnrichmentAIRequest(
            word="fiets",
            meaning="xe đạp",
            study_language=dutch,
            native_label="Tiếng Việt",
        )
    )
    assert enriched.forms == {"plural": "fietsen"}

    lem = provider.lemmatize_word(
        LemmatizeWordRequest(
            word="bel",
            sentence="Ik bel je morgen op.",
            study_language=dutch,
            native_label="Tiếng Việt",
        )
    )
    assert lem.lemma == "opbellen"

    assert len(client.calls) == 5
    for call in client.calls:
        assert call["model"] == "gpt-6-luna"
        assert call["reasoning_effort"] == "none"
        assert "temperature" not in call
        assert "top_p" not in call
        assert "max_tokens" not in call
        assert call["response_format"] == {"type": "json_object"}

    # Lemmatize specifically enforces max_completion_tokens=160 when reasoning_effort="none"
    assert client.calls[-1]["max_completion_tokens"] == 160
    assert provider.last_call_metrics is not None
    assert provider.last_call_metrics["requested_model"] == "gpt-6-luna"
    assert provider.last_call_metrics["reasoning_effort"] == "none"
    assert provider.last_call_metrics["total_tokens"] == 165


def test_reasoning_effort_override_and_validation(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setattr(config, "OPENAI_REASONING_EFFORT", "low")

    provider = OpenAIProvider(api_key="sk-test-valid-placeholder-key-123456")
    client = _attach_fake_client(
        provider,
        lambda _kw: _make_fake_response(
            json.dumps({"lemma": "gaan", "meaning": "đi", "part_of_speech": "verb", "note": ""}),
            reasoning_tokens=120,
        ),
    )
    res = provider.lemmatize_word(
        LemmatizeWordRequest(
            word="ging",
            sentence="Hij ging naar huis.",
            study_language=languages.resolve_language("nl"),
            native_label="Tiếng Việt",
        )
    )
    assert res.lemma == "gaan"
    # Active reasoning effort automatically scales lemmatize cap to avoid empty truncated outputs.
    assert client.calls[0]["reasoning_effort"] == "low"
    assert client.calls[0]["max_completion_tokens"] >= 512
    assert "temperature" not in client.calls[0]
    assert provider.last_call_metrics["reasoning_tokens"] == 120

    # Invalid OPENAI_REASONING_EFFORT fails closed before calling OpenAI
    monkeypatch.setattr(config, "OPENAI_REASONING_EFFORT", "invalid_level")
    called = []
    _attach_fake_client(provider, lambda _kw: called.append(1))
    with pytest.raises(AIError, match="OPENAI_REASONING_EFFORT"):
        provider.lemmatize_word(
            LemmatizeWordRequest(
                word="ging",
                sentence="Hij ging weg.",
                study_language=languages.resolve_language("nl"),
                native_label="Tiếng Việt",
            )
        )
    assert called == []


def test_backward_compatibility_with_gpt4o_mini_and_custom_base_url(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_MODEL", "gpt-4o-mini")
    monkeypatch.setattr(config, "OPENAI_REASONING_EFFORT", "none")
    monkeypatch.setattr(config, "OPENAI_BASE_URL", None)

    provider = OpenAIProvider(api_key="sk-test-valid-placeholder-key-123456")
    client = _attach_fake_client(
        provider,
        lambda _kw: _make_fake_response(
            json.dumps({"lemma": "gaan", "meaning": "đi", "part_of_speech": "verb", "note": ""}),
            model="gpt-4o-mini",
        ),
    )
    provider.lemmatize_word(
        LemmatizeWordRequest(
            word="ging",
            sentence="Hij ging weg.",
            study_language=languages.resolve_language("nl"),
            native_label="Tiếng Việt",
        )
    )
    call = client.calls[0]
    assert call["model"] == "gpt-4o-mini"
    assert call["temperature"] == 0.1
    assert "reasoning_effort" not in call
    assert call["max_completion_tokens"] == 160
    assert "max_tokens" not in call

    # Non-OpenAI custom base_url with legacy non-reasoning model preserves legacy max_tokens
    compat_provider = OpenAIProvider(
        api_key="sk-test-valid-placeholder-key-123456",
        model="gpt-4o-mini",
        base_url="http://127.0.0.1:8080/v1",
    )
    compat_client = _attach_fake_client(
        compat_provider,
        lambda _kw: _make_fake_response(
            json.dumps({"lemma": "gaan", "meaning": "đi", "part_of_speech": "verb", "note": ""}),
            model="gpt-4o-mini",
        ),
    )
    compat_provider.lemmatize_word(
        LemmatizeWordRequest(
            word="ging",
            sentence="Hij ging weg.",
            study_language=languages.resolve_language("nl"),
            native_label="Tiếng Việt",
        )
    )
    assert compat_client.calls[0]["max_tokens"] == 160
    assert "max_completion_tokens" not in compat_client.calls[0]


@pytest.mark.parametrize(
    "case_name,response_or_exc,expected_substr",
    [
        ("empty_choices", _make_fake_response("", empty_choices=True), "không trả về phản hồi"),
        ("empty_content", _make_fake_response(""), "phản hồi rỗng"),
        ("none_content", _make_fake_response(None), "phản hồi rỗng"),
        (
            "empty_truncated_length",
            _make_fake_response("", finish_reason="length"),
            "giới hạn token",
        ),
        (
            "truncated_partial_json",
            _make_fake_response('{"lemma": "gaan"', finish_reason="length"),
            "cắt ngắn",
        ),
        (
            "truncated_complete_json_length",
            _make_fake_response('{"lemma": "gaan"}', finish_reason="length"),
            "cắt ngắn",
        ),
        (
            "refusal",
            _make_fake_response("", refusal="Cannot comply"),
            "từ chối",
        ),
        (
            "content_filter",
            _make_fake_response("", finish_reason="content_filter"),
            "bộ lọc nội dung",
        ),
        ("invalid_json", _make_fake_response("not json at all"), "không phải JSON"),
        ("non_object_json_list", _make_fake_response('["a", "b"]'), "không phải đối tượng"),
        ("provider_exception", RuntimeError("HTTP 400 unsupported param"), "Không gọi được OpenAI"),
    ],
)
def test_chat_json_error_handling(case_name, response_or_exc, expected_substr):
    provider = OpenAIProvider(api_key="sk-test-valid-placeholder-key-123456", model="gpt-6-luna")

    def _handler(_kwargs):
        if isinstance(response_or_exc, Exception):
            raise response_or_exc
        return response_or_exc

    _attach_fake_client(provider, _handler)
    with pytest.raises(AIError, match=expected_substr):
        provider._chat_json("sys", "usr")


def test_chat_json_accepts_multipart_text_content():
    provider = OpenAIProvider(api_key="sk-test-valid-placeholder-key-123456", model="gpt-6-luna")
    _attach_fake_client(
        provider,
        lambda _kw: _make_fake_response(
            [{"type": "text", "text": '{"lemma": "het huis", "meaning": "ngôi nhà"}'}]
        ),
    )
    data = provider._chat_json("sys", "usr")
    assert data == {"lemma": "het huis", "meaning": "ngôi nhà"}


def test_all_five_account_server_ai_routes_with_gpt6_luna_provider(monkeypatch, tmp_path):
    """Exercise /api/grade, /api/reading, /api/listening, /api/enrich, /api/lemmatize
    through real account_server.Handler backed by OpenAIProvider(model='gpt-6-luna')."""
    monkeypatch.setenv("LEMMATIZE_QUOTA_DIR", str(tmp_path))
    monkeypatch.delenv("STUDY_SYNC_ENABLED", raising=False)
    monkeypatch.setattr(config, "OPENAI_MODEL", "gpt-6-luna")
    monkeypatch.setattr(config, "OPENAI_REASONING_EFFORT", "")
    monkeypatch.setattr(config, "OPENAI_BASE_URL", None)
    account_server._reset_lemmatize_guard()

    accounts_dir = tmp_path / "accounts"
    accounts_dir.mkdir(parents=True, exist_ok=True)
    account_store.add_user("luna_tester", "StrongPass123!", folder=str(accounts_dir))
    orig_login = account_store.login
    orig_user = account_store.user_for_token
    monkeypatch.setattr(account_store, "login", lambda u, p: orig_login(u, p, folder=str(accounts_dir)))
    monkeypatch.setattr(account_store, "user_for_token", lambda t: orig_user(t, folder=str(accounts_dir)))

    provider = OpenAIProvider(api_key="sk-test-valid-placeholder-key-123456", model="gpt-6-luna")
    mode = {"fail_next": False}

    def _handler(kwargs):
        if mode["fail_next"]:
            mode["fail_next"] = False
            return _make_fake_response("", finish_reason="length")
        sys_prompt = kwargs["messages"][0]["content"]
        if "question_groups" in sys_prompt:
            payload = {
                "title": "Test",
                "level": "A2",
                "passage": "Ik woon in een huis.",
                "translation_vi": "Tôi sống trong một ngôi nhà.",
                "glossary": [{"word": "het huis", "vi": "ngôi nhà"}],
                "question_groups": [
                    {
                        "type": "multiple_choice_single",
                        "instructions": "Chọn đáp án.",
                        "questions": [
                            {
                                "number": 1,
                                "prompt": "Waar woont de schrijver?",
                                "options": [{"key": "A", "text": "In een huis"}, {"key": "B", "text": "Op zee"}],
                                "answer": "A",
                                "explanation_vi": "Trong bài.",
                            }
                        ],
                    }
                ],
            }
        elif "ONE short listening" in sys_prompt:
            payload = {
                "text": "De trein vertrekt om acht uur.",
                "question": "Hoe laat vertrekt de trein?",
                "answer": "om acht uur",
                "alternatives": ["acht uur"],
                "meaning": "Tàu khởi hành lúc tám giờ.",
            }
        elif "is_correct_usage" in sys_prompt:
            payload = {
                "is_correct_usage": True,
                "score": 0.9,
                "feedback_vi": "Đúng ngữ pháp.",
                "corrected_sentence": "Ik heb een fiets.",
                "suggested_sentence": "De fiets is snel.",
            }
        elif '"forms":' in sys_prompt:
            payload = {
                "part_of_speech": "noun",
                "forms": {"plural": "huizen"},
                "examples": [{"text": "Het huis is groot.", "meaning": "Ngôi nhà lớn."}],
            }
        else:
            payload = {
                "lemma": "het huis",
                "meaning": "ngôi nhà",
                "part_of_speech": "noun",
                "note": "số nhiều của huis",
            }
        return _make_fake_response(json.dumps(payload), model="gpt-6-luna")

    client = _attach_fake_client(provider, _handler)
    set_service(AIService(provider=provider))

    server = ThreadingHTTPServer(("127.0.0.1", 0), account_server.Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"

    def _req(method: str, path: str, body=None, token: str = "") -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    try:
        st, login_body = _req("POST", "/api/login", {"username": "luna_tester", "password": "StrongPass123!"})
        assert st == 200
        tok = login_body["token"]

        st, grade_res = _req(
            "POST",
            "/api/grade",
            {"word": "fiets", "sentence": "Ik heb een fiets.", "meaning": "xe đạp", "language": "nl", "native": "vi"},
            token=tok,
        )
        assert st == 200 and grade_res["is_correct_usage"] is True

        st, read_res = _req(
            "POST",
            "/api/reading",
            {"words": [{"word": "het huis", "vi": "ngôi nhà"}], "language": "nl", "native": "vi", "level": "A2"},
            token=tok,
        )
        assert st == 200 and read_res["source"] == "ai"

        st, list_res = _req(
            "POST",
            "/api/listening",
            {"words": [{"word": "trein", "meaning": "tàu hỏa"}], "language": "nl", "native": "vi", "level": "A2"},
            token=tok,
        )
        assert st == 200 and list_res["answer"] == "om acht uur"

        st, enrich_res = _req(
            "POST",
            "/api/enrich",
            {"word": "huis", "meaning": "ngôi nhà", "language": "nl", "native": "vi"},
            token=tok,
        )
        assert st == 200 and enrich_res["forms"]["plural"] == "huizen"

        st, lem_res = _req(
            "POST",
            "/api/lemmatize",
            {"word": "huizen", "sentence": "De huizen zijn mooi.", "language": "nl", "native": "vi"},
            token=tok,
        )
        assert st == 200 and lem_res["lemma"] == "het huis"

        # Truncated empty provider response surfaces cleanly via safe HTTP 400 contract without crashing
        mode["fail_next"] = True
        st, err_res = _req(
            "POST",
            "/api/lemmatize",
            {"word": "huizen", "sentence": "De huizen zijn mooi.", "language": "nl", "native": "vi"},
            token=tok,
        )
        assert st == 400 and err_res.get("error") == "Không chuẩn hóa được từ lúc này."

        assert len(client.calls) == 6
        for call in client.calls:
            assert call["model"] == "gpt-6-luna"
            assert call["reasoning_effort"] == "none"
            assert "temperature" not in call
            assert "max_tokens" not in call
    finally:
        set_service(None)
        account_server._reset_lemmatize_guard()
        server.shutdown()
        server.server_close()
