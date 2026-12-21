# Current state

> HOT rolling snapshot. Soft budget ~8–12 KB UTF-8. Historical narrative: Git pathspecs + [archive/INDEX.md](archive/INDEX.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](agent_playbook/KNOWLEDGE_LIFECYCLE.md).

## Product position (released vs merged vs pending)

| Layer | State |
|-------|--------|
| **Public release** | **v1.6.1** (Owner-authorized release 2026-12-20 from `main`, adding Tech Lead–accepted PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) `d1ab6b026a0b` on top of v1.6.0 / PR #46 `7230ab0` / PR #47 `9c5bfed…`). Historical v1.5.0 release (`154bf03c…`, 978 passed / 24 skipped / 0 failed) remains backed up locally as `langstudyguard.v1.5.0.exe.bak`. |
| **Merged on main** | Phases **19.2B–19.6**, **20.1–20.3A**, **20.3B R4** (PR #46 `7230ab0`), **UI Unification + Unified Locked/Unlocked Adaptive Vocabulary** (PR #47 `9c5bfed…`, impl `c7eb6a7e2baf`), and **Reading Hybrid Lemmatization & Consistency Closure** (PR #48 `d1ab6b026a0b`, impl `385292eb441f`). |
| **Phase 20.1 / 20.2** | **CLOSED** on main. 20.1 PR [#43](https://github.com/nguyenthaibinh19/EnglishApp/pull/43). 20.2 Architect `APP_20D2_ARCHITECT_ACCEPTED_CLOSED`. |
| **Phase 20.3A** | **CLOSED** — `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED` / `APP_20D3A_CLOSED_PRODUCTION_RC`. PR [#45](https://github.com/nguyenthaibinh19/EnglishApp/pull/45) merge `81b53d7b8d592fe8bdc418cfb9b444a4b230d273`. Adaptive Owner-accepted (`APP_20D3A_ADAPTIVE_OWNER_TRIAL_ACCEPTED`). Proposed **v1.6.0** merged, **not** released. |
| **Knowledge lifecycle V1** | **Architect-accepted closed** (`APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`). |
| **Continuous Leader handoff V1** | **Architect-accepted closed** (`APP_CONTINUOUS_LEADER_HANDOFF_V1_ARCHITECT_ACCEPTED_CLOSED`). Permanent kickoff: [LEADER_ONBOARDING_PROMPT.md](agent_playbook/LEADER_ONBOARDING_PROMPT.md). |
| **Genuine Leader transition** | **CLOSED** — `APP_GENUINE_LEADER_HANDOFF_V1_CLOSED` / docs closeout accepted. Historical ChatGPT Leader conversation. |
| **Phase 20.3B** | **Activation-safety preflight R4 accepted & MERGED (PR #46 `7230ab0`)** — `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`; independent 55 pass / 7 UNVERIFIED skips / 0 fail. Separate frozen R4 RC smoke remains NOT STARTED; Gate 3 rollback reader closure remains **UNVERIFIED** (`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`). [checklist](plans/PHASE-20.3B-production-connected-validation-checklist.md). |

## Architecture & operations (short)

- Desktop is local-first. Production AI credentials stay **server-side**. `LocalAIProvider` **NOT AUTHORIZED**.
- **Production Cloud Sync (three facts):** (1) historical pilot **ON** 2026-11-24; (2) **not rechecked** 2026-11-27; (3) further activation still **Owner-gated**. `SKIPPED` ≠ restore success.
- Runtime modes: local-candidate / isolated 20d2 / network-refused 20d3 / production-connected RC / installed production — `learning_runtime` policy.
- Practice / sentence records **device-local**. Genuine production persistence requires verified identity and exact AppData. Identity: [ADR-025](decisions/ADR-025-environment-identity-and-isolation.md).
- Public `v1.6.0` (canonical `main`): both unlocked and locked ScreenGuard Vocabulary route to unified single-exercise Adaptive Vocabulary (`adaptive_vocab_allowed`); Sentence Practice remains unlocked-only (`adaptive_unlocked_allowed`). Historical `v1.5.0` remained classic `VocabQuizApp`.

### Operational recovery boundaries (concise)

- Do not promote `.local\20d1-candidate\`, `.local\20d2-readiness\`, prior RC AppData, or recovery roots as production.
- Authorized 20d3 RC: independent frozen layout under `.local\20d3-release\`; network-refused data exact `<base>/data`; connected data exact `<base>/data-connected`; `LG_AUTHORIZED_RC_ROOT` must match. Ordinary production AppData: `%APPDATA%\langstudyguard` when genuine production is authorized.
- Backup timers gated; `SKIPPED` is not restore success.
- UNSAFE audit / `--lock` DEFERRED / D5A2D2–D3 FAIL — [NEGATIVE_KNOWLEDGE.md](agent_playbook/NEGATIVE_KNOWLEDGE.md).

## Current task / review checkpoint

- **Merged PRs on canonical `main` (2026-12-20):**
  - PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46) (`phase20.3b/production-connected-validation`) merged at `7230ab0` (`APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`).
  - PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) (`feat/ui-unification`, impl `c7eb6a7e2baf`, docs `cade1c145440`) merged at `9c5bfed5cdd1a90337fb5901e55573435c07aeec` (`APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` at source-review level).
  - PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (`feat/reading-lemmatization`, final accepted impl `385292eb441f`, docs `7c7034738fc3`) **Tech Lead accepted & merged into `main`** at `d1ab6b026a0ba5cd5e231eb5b81fe2bf6fc71b21`:
    - Reading Hybrid Contextual Lemmatization with F1–F6, B1–B3, and C1–C2 protections (conservative offline lemmatization & `dictionary.lookup_with_headword`, word/meaning provenance preserving manual meanings on edit and explicit `AI refine`, empty-word rejection, worker-owned `finally` inflight cleanup, authoritative account-bound `LemmatizeAuthContext`, article-aware duplicates, strict AI/HTTP validation with `max_tokens=160` and in-process `429` limits, ScreenGuard-safe overlay).
    - Test evidence (`385292eb441f`): `tests/test_reading_lemmatization.py` **`173 passed / 0 skipped / 0 failed`**; focused + 17 adjacent suites (Reading, Dictionary, AI, Vocab, Account, Env Isolation, ScreenGuard) **`347 passed / 0 skipped / 0 failed`**. Historical `2a48918b7d8d` combined full run: `1,378 passed / 26 skipped / 11 failed / 14 errors` (`10` pre-existing host/baseline failures + transient/dual-Tk single-process artifacts).
  - **Public release `v1.6.1`:** Owner-authorized build from `main` (`channel=production`, `version=1.6.1`, `bundled_secrets.json` containing only `account_server_url=https://langstudyguard.com`), installed locally to `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe` (preserving `langstudyguard.v1.5.0.exe.bak` untouched), and published on GitHub Releases as `v1.6.1` (`langstudyguard.zip`). Independent Codex QA was not run prior to Owner-authorized `v1.6.0`/`v1.6.1` releases.
  - **VPS `/api/lemmatize` hardening & deploy preflight/rollback closure on `main` (`d581b4a1f2c4` + `e2e97da80c5a` + `a4897d8e19fd` + Bash `errexit` fix `a5502e9eb5cd`, `DEVELOPER-TESTED`, live VPS NOT YET EXECUTED):**
    - Live read-only Hetzner preflight on `020862c6cc51` passed account-server health, Caddy v2.11.4, candidate Caddy validation, and matched 8 existing peer modules, while identifying missing `app_environment.py` on the live VPS (imported by `config.py`). Live `listening.py` exists on the VPS (its differences vs `main` are desktop-only audio/session changes) and is intentionally kept in `REQUIRED_EXISTING_PEERS` without overwriting.
    - Corrected `deploy/hetzner/deploy_lemmatize_update.sh` (`a5502e9eb5cd`): includes `app_environment.py` in the exact 10-file bounded manifest, validates candidate `Caddyfile` and runs staged Python import validation on a temporary `.py` copy BEFORE touching `/opt/language-guard` or `/etc/caddy/Caddyfile`, writes a validated `REPLACED`/`ADDED`/`REPLACED_CADDY` rollback manifest, enforces all-or-nothing pre-validation before rollback (rejecting missing backup files, symlinks, path traversal, or unknown actions without partial restores), explicitly propagates failures with `|| return 1` for every critical command in `restart_services`, `check_live_health`, `check_rollback_health`, and `restore_from_backup` (safe under Bash `errexit` suppression in `if !` / OR-list contexts), bounds every `curl` probe with `--connect-timeout 5 --max-time 10`, and preserves `.env`, `accounts.db`, `study_sync.db`, `STUDY_SYNC_ENABLED`, systemd timers, and `/opt/language-guard-offbox`.
    - Test evidence (`a5502e9eb5cd`): `bash -n` (exit 0, pure LF) + `test_vps_lemmatize_deploy_preflight.py` (6 tests, including `TEST_MODE=0` mocked `systemctl`/`curl`/`caddy`/`chown`/`install` regressions under `if !` and OR-list contexts) + `test_hetzner_package.py` + `test_reading_lemmatization.py` (`175`) + `test_sync_api.py` + `test_login_api_compatibility.py` = **`208 passed / 0 skipped / 0 failed`**.
    - Live VPS execution status: NOT EXECUTED in this correction; ready for Owner-authorized execution on the Hetzner VPS. OpenAI account billing cap remains an Owner-managed safeguard alongside the `5000/day` server global cap.
  - **Merged PR #49 (`feat/openai-gpt6-luna-migration`) on canonical `main` (`912c62bf1e27`, accepted impl `039dbdad6fc9`, approved review HEAD `71c9d1c4d188` — `TECH LEAD ACCEPTED`, `APP_OPENAI_MIGRATION_APPROVED_FOR_CANONICAL_MERGE`; production deployment NOT STARTED; live verification PENDING):**
    - Owner VPS preflight (2026-12-21) confirmed live VPS currently runs `OPENAI_MODEL=gpt-4o-mini` with `OpenAI SDK 3.20.0`, `language-guard.service=active`, `caddy.service=active` ahead of the 2027-01-14 `gpt-4o-mini` API shutdown.
    - All accepted changes merged into `main`: GPT-6 Luna provider migration (`max_completion_tokens`, task-specific output limits across all 5 AI ops, `reasoning_effort="none"`, no unsupported `temperature`, unconditional fail-closed `refusal`/`content_filter`, `gpt-4o-mini` backward compatibility), isolated `--ai-only` 5-file deployment preserving `/etc/caddy/Caddyfile` & website routing byte-for-byte, root-owned `0700` backup hierarchy `/var/backups/language-guard-admin/updates`, P1 drop-privilege `safe_app_fs` + `dir_fd`/`O_NOFOLLOW | O_DIRECTORY`/`lstat` symlink rejection/atomic `renameat` (zero root path-based `cp`/`chown`/`chmod`/`rm`/`mv`/`mkdir` on `APP_DIR`, preserving root-only `0700`/`0600` backup confidentiality), and P2 removal of `-p Environment`/`-p EnvironmentFiles` from `systemctl show` while retaining `MainPID` + `/proc/<MainPID>/environ` allowlisted in-memory inspection.
    - Test evidence (`039dbdad6fc9` / merged `912c62bf1e27`): `CRLF_COUNT=0`, `bash -n` on both Git Bash and Ubuntu Linux Bash (exit 0); `tests/test_vps_lemmatize_deploy_preflight.py` = **`12 passed / 0 skipped / 0 failed`** (incl. 2 real Ubuntu WSL Linux kernel `root` vs `daemon` privilege/symlink suites) + 10 AI/API suites = **`303 passed / 0 skipped / 0 failed`** (`315/315` total across all 11 suites); prior bounded live synthetic API smoke (`a6cbf50912c2`, 7 calls, SDK `3.16.2`) = **`7/7 passed`**.
    - Production VPS deployment: **NOT STARTED**. Live verification: **PENDING**. Personal AI Brain sync deferred until production deployment and live verification documentation checkpoint.
  - **Merged PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) (`feature/web-account-registration-permissions`) on canonical `main` (`e4e59162ea4e83551c68f677f05375c93cc8ba27`, approved impl `e4d9ec26d222edaa1f042a75d09947a0a91318ea`, approved review HEAD `d7d8200560aee3fe8ee8fbe06d8027b1f647d35e`, accepted website dependency `langstudyguard-web` @ `f6dea3081333f9e07fa3c6698217687a6ce1a5c8` — `TECH LEAD CODE ACCEPTED`, `APP_PUBLIC_BETA_CODE_REVIEW_ACCEPTED`, FEATURE FREEZE; Production deployment: NOT STARTED; Live verification: PENDING; Public registration: NOT OPEN):**
    - Independent Tech Lead probes passed (identical HTTP `200` resend responses across all 5 transaction states; durable root activation marker survives pause & empty DB; pre-Public-Beta rollback permanently blocked; F1 atomic `login()` verified). Byte-for-byte parity of all non-`.ai/` files verified between merged `main` (`e4e59162ea4e`) and approved review HEAD (`d7d8200560ae`).
    - Test evidence (`e4d9ec26d222`): `CRLF_COUNT=0`, `bash -n` exit `0` (Git Bash & Ubuntu WSL); 13-file focused + adjacent suite **`337 passed / 0 skipped / 0 failed`** (`test_public_beta_deploy_and_rollback.py` `11` incl. resend confidentiality, durable marker surviving pause + empty DB, F1 races, and real Ubuntu WSL `root` vs `daemon` suite; `test_web_account_registration.py` `11`; `test_vps_lemmatize_deploy_preflight.py` `12` incl. 2 WSL suites; plus 10 AI/Sync/Login/Package suites). API contract: [PUBLIC-BETA-ACCOUNT-AND-QUOTA.md](plans/PUBLIC-BETA-ACCOUNT-AND-QUOTA.md); pinned-SHA deploy & Caddy private-smoke runbook: [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md).
- **Owner Memory sync:** run `sync-brain.cmd` / `brain sync --project-id english-app` against verified `origin/main` after `v1.6.1` release push. Layer 4 finding `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` remains tracked separately.
- **Coordination:** [ACTIVE_HANDOFF.md](agent_playbook/ACTIVE_HANDOFF.md).

## Applicable restrictions

- No public release / installed EXE / Startup / actual ScreenGuard lock without Owner authorization.
- No live production backend / live AI / real learner AppData without a new Owner-gated 20.3B brief.
- **18B.9 PAUSED, NOT CLOSED.** Drive **NOT CONFIGURED**. **18B.10B–E NOT AUTHORIZED**.
- External read-only AI Memory MCP pilot **approved**; in-product AI Memory / Taste Skill **not authorized**.
- Do not reopen accepted R4 or introduce R5 from documentation work.

## Next authorized action

1. **FEATURE FREEZE — Await Owner-controlled SSH deployment** from pinned canonical `main` (`e4e59162ea4e` / docs closeout HEAD; non-doc parity verified against `d7d8200560ae`) using [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md):
   - Stage 1 dark deploy (`PUBLIC_REGISTRATION_ENABLED=0`, `sudo bash deploy/hetzner/deploy_lemmatize_update.sh --public-beta`; production already runs `gpt-6-luna`) + verify Caddy `header_up X-Real-IP {remote_host}` at the live boundary.
   - Stage 2 private live smoke: record durable marker (`--record-public-beta-activation --reason private-live-smoke`), enforce temporary Caddy edge restriction (`@public_beta_signup_smoke_gate` with separate matched `header` directives), run 6-step smoke with `langstudyguard-web@f6dea3081333f9e07fa3c6698217687a6ce1a5c8` + Desktop `v1.6.1`.
   - Stage 3 public opening ONLY after smoke passes and Owner explicitly approves; then record live checkpoint in `.ai/` and sync Personal AI Brain.
2. Track remaining open gates separately as Owner prioritizes: Gate 3 rollback-reader closure (`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`), 7 R4 Windows symlink/handle cases, optional independent Codex QA, and Brain Layer 4 freshness (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## Pointers (WARM)

- [invariants.md](invariants.md) · [architecture.md](architecture.md) · [roadmap.md](roadmap.md)
- [archive/INDEX.md](archive/INDEX.md) · [AI_AGENT_WORKFLOW.md](agent_playbook/AI_AGENT_WORKFLOW.md)
