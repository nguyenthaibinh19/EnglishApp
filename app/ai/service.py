"""AI service: routing between account-server proxy and a concrete AIProvider."""

from __future__ import annotations

from typing import Optional

import config
import languages
from ai.base import (
    AIError,
    AIProvider,
    GradeRequest,
    GradeResult,
    LemmatizeAuthContext,
    LemmatizeWordRequest,
    LemmatizeWordResult,
    ListeningRequest,
    ReadingRequest,
    VocabularyEnrichmentAIRequest,
    VocabularyEnrichmentAIResult,
    sanitize_enrichment_ai_payload,
    sanitize_lemmatize_ai_payload,
)
from ai.openai_provider import OpenAIProvider
from listening import ListeningItem
from listening_content import ListeningContentError, normalize_listening_item

_service: Optional["AIService"] = None


def _study_language_from_profile(profile: Optional[dict]):
    if isinstance(profile, dict) and profile.get("code"):
        return languages.resolve_language(str(profile["code"]))
    return languages.resolve_language(config.active_code())


class AIService:
    """StudyGuard AI use cases. Inject any AIProvider (OpenAI, fake, future local)."""

    def __init__(self, provider: Optional[AIProvider] = None):
        self._provider = provider

    @property
    def provider(self) -> AIProvider:
        if self._provider is None:
            self._provider = OpenAIProvider()
        return self._provider

    def is_configured(self) -> bool:
        return config.ai_is_configured()

    def grade_answer(
        self,
        target_word: str,
        user_sentence: str,
        meaning: str = "",
        profile: dict = None,
        native_label: str = None,
        level: str = None,
        *,
        use_account_proxy: bool = True,
    ) -> GradeResult:
        # Desktop + token: proxy qua account server (key không vào exe).
        if use_account_proxy and config.uses_account_server() and profile is None:
            import account_client

            try:
                data = account_client.grade_sentence(target_word, user_sentence, meaning)
            except account_client.AccountError as error:
                raise AIError(str(error)) from error
            return GradeResult(
                is_correct_usage=bool(data.get("is_correct_usage")),
                score=float(data.get("score") or 0.0),
                feedback_vi=str(data.get("feedback_vi") or "").strip(),
                corrected_sentence=str(data.get("corrected_sentence") or "").strip(),
                suggested_sentence=str(data.get("suggested_sentence") or "").strip(),
            )

        request = GradeRequest(
            target_word=target_word,
            user_sentence=user_sentence,
            meaning=meaning or "",
            study_language=_study_language_from_profile(profile),
            native_label=native_label or config.native_label(),
            level=level or config.READING_LEVEL,
        )
        return self.provider.grade_answer(request)

    def generate_reading(
        self,
        entries: list,
        level: str = None,
        passage_words: int = None,
        profile: dict = None,
        native_label: str = None,
        *,
        use_account_proxy: bool = True,
    ) -> dict:
        if use_account_proxy and config.uses_account_server() and profile is None:
            import account_client

            try:
                return account_client.generate_reading(entries)
            except account_client.AccountError as error:
                raise AIError(str(error)) from error

        request = ReadingRequest(
            entries=list(entries or []),
            study_language=_study_language_from_profile(profile),
            native_label=native_label or config.native_label(),
            level=(level or config.READING_LEVEL),
            passage_words=passage_words or config.READING_PASSAGE_WORDS,
        )
        return self.provider.generate_reading(request)

    def generate_listening(
        self,
        entries: list,
        *,
        language_code: str = None,
        native_code: str = None,
        native_label: str = None,
        level: str = None,
        profile: dict = None,
        use_account_proxy: bool = True,
    ) -> ListeningItem:
        """Generate one validated ListeningItem. Explicit language ownership."""
        code = str(
            language_code
            or (profile or {}).get("code")
            or ""
        ).strip().lower()
        native = str(native_code or config.native_code()).strip().lower()
        label = native_label or (
            "English" if native == "en" else config.native_label()
        )
        cefr = str(level or config.READING_LEVEL).strip().upper()

        if use_account_proxy and config.uses_account_server() and profile is None:
            import account_client

            try:
                data = account_client.generate_listening(
                    entries,
                    language_code=code or None,
                    native_language=native,
                    level=cefr,
                )
            except account_client.AccountError as error:
                raise AIError(str(error)) from error
            try:
                return normalize_listening_item(data)
            except ListeningContentError as error:
                raise AIError(str(error)) from error

        study = None
        if profile is not None:
            study = _study_language_from_profile(profile)
        elif code:
            study = languages.resolve_language(code)
        else:
            study = languages.resolve_language(config.active_code())

        request = ListeningRequest(
            entries=tuple(entries or ()),
            study_language=study,
            native_label=label,
            native_code=native,
            level=cefr,
        )
        return self.provider.generate_listening(request)

    def enrich_vocabulary(
        self,
        word: str,
        meaning: str,
        part_of_speech: str = "",
        profile: dict = None,
        native_label: str = None,
        *,
        use_account_proxy: bool = True,
    ) -> VocabularyEnrichmentAIResult:
        """Propose enrichment only. Never writes vocab.json."""
        if use_account_proxy and config.uses_account_server() and profile is None:
            import account_client

            try:
                data = account_client.enrich_vocabulary(
                    word, meaning, part_of_speech=part_of_speech
                )
            except account_client.AccountError as error:
                raise AIError(str(error)) from error
            return sanitize_enrichment_ai_payload(data)

        request = VocabularyEnrichmentAIRequest(
            word=word,
            meaning=meaning or "",
            study_language=_study_language_from_profile(profile),
            native_label=native_label or config.native_label(),
            part_of_speech=part_of_speech or "",
        )
        return self.provider.enrich_vocabulary(request)

    def lemmatize_word(
        self,
        word: str,
        sentence: str = "",
        profile: dict = None,
        native_label: str = None,
        *,
        language_code: str = None,
        native_code: str = None,
        use_account_proxy: bool = True,
        auth_context: Optional[LemmatizeAuthContext] = None,
        account_generation_reader=None,
    ) -> LemmatizeWordResult:
        """Propose contextual citation form / meaning only. Never mutates vocab.

        Accepts explicit ``language_code`` and ``native_code`` so desktop UI
        callers can pass a captured popup snapshot without passing ``profile``
        (preserving account-server proxy routing).

        When ``auth_context`` is provided, the initiating authentication mode
        and account identity are strictly enforced before dispatch:
        - Account-proxied requests revalidate that the same account/token/epoch
          is still active and pass the bound token explicitly to
          ``account_client.lemmatize_word``; they NEVER substitute another
          account's token and NEVER fall back to a direct desktop provider if
          the account session is lost.
        - Explicitly non-account requests (``use_account_proxy=False``) verify
          that the app has not switched into an account-proxied session before
          calling the configured local/dev provider.
        """
        explicit_lang = (
            str(language_code).strip().lower() if language_code is not None else ""
        )
        if language_code is not None and not languages.is_supported_language(explicit_lang):
            raise AIError("Ngôn ngữ không được hỗ trợ.")
        explicit_native = (
            str(native_code).strip().lower() if native_code is not None else ""
        )
        if native_code is not None and explicit_native not in ("vi", "en"):
            raise AIError("Ngôn ngữ gốc không hợp lệ.")

        code = explicit_lang or str((profile or {}).get("code") or "").strip().lower()
        native = explicit_native or config.native_code()
        label = native_label or (
            "English" if native == "en" else "Tiếng Việt"
        )

        def _revalidate_auth_context() -> None:
            if auth_context is None:
                return
            current_gen = 0
            if callable(account_generation_reader):
                try:
                    current_gen = int(account_generation_reader() or 0)
                except Exception as exc:
                    raise AIError("Không xác minh được phiên tài khoản hiện tại.") from exc
                if current_gen != int(auth_context.account_generation):
                    raise AIError("Phiên đăng nhập đã thay đổi.")
            if int(config.account_auth_epoch()) != int(auth_context.auth_epoch):
                raise AIError("Phiên đăng nhập đã thay đổi.")
            if auth_context.use_account_proxy:
                live_token = str(config.account_token() or "")
                live_uid = int(config.account_user_id() or 0)
                if (
                    not config.uses_account_server()
                    or not auth_context.token
                    or not live_token
                    or live_token != auth_context.token
                    or live_uid != int(auth_context.user_id)
                ):
                    raise AIError("Phiên đăng nhập đã thay đổi hoặc đã đăng xuất.")
            else:
                if config.uses_account_server():
                    raise AIError("Chế độ tài khoản đã thay đổi.")

        if auth_context is not None:
            if auth_context.use_account_proxy:
                # Bound account-proxy context is authoritative: contradictory
                # routing arguments (profile or use_account_proxy=False) must
                # fail closed rather than falling through to the direct provider.
                if not use_account_proxy or profile is not None:
                    raise AIError("Ngữ cảnh định tuyến tài khoản không hợp lệ.")
                _revalidate_auth_context()
                should_proxy = True
            else:
                _revalidate_auth_context()
                should_proxy = False
        else:
            should_proxy = bool(use_account_proxy and config.uses_account_server() and profile is None)

        if should_proxy:
            import account_client

            client_kwargs = {
                "language_code": code or None,
                "native_language": native,
            }
            if auth_context is not None:
                client_kwargs["token"] = auth_context.token
                client_kwargs["auth_revalidator"] = _revalidate_auth_context
            try:
                data = account_client.lemmatize_word(
                    word,
                    sentence,
                    **client_kwargs,
                )
            except account_client.AccountError as error:
                raise AIError(str(error)) from error
            return sanitize_lemmatize_ai_payload(data)

        if profile is not None:
            pcode = str(profile.get("code") or "").strip().lower()
            if not languages.is_supported_language(pcode):
                raise AIError("Ngôn ngữ không được hỗ trợ.")
            study = languages.get_language(pcode)
        elif code:
            study = languages.get_language(code)
        else:
            study = languages.resolve_language(config.active_code())
        if study is None:
            raise AIError("Ngôn ngữ không được hỗ trợ.")

        request = LemmatizeWordRequest(
            word=word,
            sentence=sentence or "",
            study_language=study,
            native_label=label,
        )
        return self.provider.lemmatize_word(request)


def get_service() -> AIService:
    global _service
    if _service is None:
        _service = AIService()
    return _service


def set_service(service: Optional[AIService]) -> None:
    """Test/DI hook. Pass None to restore default lazy construction."""
    global _service
    _service = service
