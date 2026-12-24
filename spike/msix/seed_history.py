"""EXPERIMENT. Invented study history, written by the app's own code. Run: seed_history.py <mode>

guest: nobody signed in. account: signed in, history not in the account. sent: it is in the account.
"""
import json, os, sys, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, "app")
root = os.environ["LG_DATA_DIR"]
mode = sys.argv[1]
nl = Path(root, "languages", "nl")
nl.mkdir(parents=True)

from attempt_history import AttemptHistory, LearningAttempt
from practice_record import build_practice_record
from practice_store import open_guest_store
from progress import Progress
from sentence_skill_record import EVIDENCE_REVIEWED, OUTCOME_REVIEWED_CORRECT, SOURCE_LOCAL, build_sentence_skill_record
from sentence_skill_store import open_guest_sentence_skill_store
from vocab_identity import assign_missing_ids

words, _ = assign_missing_ids(json.load(open("data/vocab.json", encoding="utf-8")))
(nl / "vocab.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
history, progress = AttemptHistory(str(nl / "attempts.jsonl"), "nl"), Progress(str(nl / "progress.json"))
practice, sentences = open_guest_store(root, "nl"), open_guest_sentence_skill_store(root, "nl")
start = datetime(2026, 12, 1, 9, tzinfo=timezone.utc)
for i in range(40):  # 10 words, 4 answers each, every fourth one wrong
    word, when, correct = words[i % 10], start + timedelta(hours=7 * i), i % 4 != 3
    history.record(LearningAttempt(
        timestamp=when.isoformat(), language_code="nl", word=word["word"], user_answer=word["word"] if correct else "synthetic",
        expected_answer=word["word"], correct=correct, verdict="exact" if correct else "wrong", prompt="synthetic", vocab_id=word["id"]))
    progress.record(word["word"], correct, reviewed_at=when, vocab_id=word["id"])
for i in range(12):
    practice.append(build_practice_record(
        practice_event_id=uuid.uuid4().hex, exercise_instance_id=uuid.uuid4().hex, session_id=uuid.uuid4().hex, vocab_id=words[i]["id"],
        language_code="nl", actual_kind="multiple_choice", intended_kind="multiple_choice", support_level="recognition", outcome="exact",
        occurred_at=(start + timedelta(hours=i)).isoformat()))
for i in range(6):
    sentences.append(build_sentence_skill_record(
        session_id=f"s{i}", exercise_instance_id=f"i{i}", submission_id=f"u{i}", exercise_id=f"e{i}", family_id="f1", content_version="v1",
        study_language="nl", cefr_level="A1", exercise_kind="fill_blank", support_level=1, outcome=OUTCOME_REVIEWED_CORRECT, grading_source=SOURCE_LOCAL,
        error_classification="none", evidence_status=EVIDENCE_REVIEWED))
practice.close(); sentences.close()
settings = {"native": "en", "language": "nl", "study_languages": ["nl"], "activities": {"reading": True, "listening": True}}
if mode != "guest":
    from account_local_store import AccountLocalStore
    from legacy_attempt_import import import_guest_attempts, read_windows_file_identity

    settings.update(account_token="SECRET-TOKEN", account_user_id=7, account_username="synthetic")
    account = AccountLocalStore(7, root)
    if mode == "sent":
        path = str(nl / "attempts.jsonl")
        reader = read_windows_file_identity if os.name == "nt" else (lambda _: "vol:x")
        account.grant_attempt_import_consent("nl", reader(path))
        print(import_guest_attempts(account, language_code="nl", path=path, identity_reader=None if os.name == "nt" else reader))
    account.close()
Path(root, "settings.json").write_text(json.dumps(settings), encoding="utf-8")
