# Public Beta GDPR register, legitimate-interest assessment and transfer checklist

> Status: **Document accepted by the Tech Lead and merged (PR [#53](https://github.com/nguyenthaibinh19/EnglishApp/pull/53), 2026-12-22). D1 and D2 were approved by the Owner on 2026-12-22. D5, D6 and D7 were decided by the Owner the same day; their operation still has to be checked. D3, D4 and D8 are open. There is no independent legal opinion on any of them** (Section 5). Not legal advice, not a certification, and not a claim that the service is compliant.
> Checked against `main` at `8f044268a8d45305c624a22b11ac8fd704a3cb97` (`app/` and `deploy/` identical to what production ran then, `7994dc59f467`) on 2026-12-22. Production changed later that day: [deployment_state.md](../deployment_state.md). Retention, log and decision entries updated 2026-12-25 from Owner-confirmed evidence; the rest was not checked again. "Source" means read in this repository. "Owner" means stated by the Owner. Nothing here was observed on the live server.
> This repository is public. The controller's name, signed agreements, account references, request logs and incident logs stay in the Owner's private compliance register.
> How to act on a request, an incident or an old archive: [GDPR_OPERATIONS.md](../procedures/GDPR_OPERATIONS.md). Real retention behaviour and its gaps are also there (Section 1).

## 1. Controller and scope

- **Controller:** the Owner, an independent developer in the Netherlands (full identity in the private register and, before launch, in the website Privacy Notice). Contact: `privacy@langstudyguard.com`, a Zoho Mail address since 2026-12-26 (Owner). The website already uses it. The live backend still names the earlier personal address until the migration is deployed, so Google can receive mail too. The Zoho agreement is not signed yet: D4 stays open ([migration](BACKEND-ZOHO-CONTACT-MIGRATION.md)).
- **Service:** Free Public Beta, registration for people aged 18 or older. Registration has been **open** since 2026-12-23 (Owner-confirmed); it was closed when this document was accepted.
- **People concerned:** registered users, people who started a registration, and people who write to the contact address.
- **Hosting:** one Hetzner server in Falkenstein, Germany (`fsn1`) (Owner).
- **Why a register is kept:** the exemption for small organisations in GDPR Article 30(5) does not cover processing that is more than occasional. Running user accounts is continuous.
- **Not covered:** `langstudyguard-web`, which is documented by its own repository.

## 2. Register of processing activities (Article 30 draft)

The Owner approved the legal bases below on 2026-12-22 (D1). **Independent legal review is outstanding,** and the approval does not cover processing identified later. Retention is summarised; the exact behaviour is in [GDPR_OPERATIONS.md](../procedures/GDPR_OPERATIONS.md) Section 1.

| # | Activity and purpose | Data | Legal basis (Art. 6(1)), Owner-approved, not legally reviewed | Recipients | Retention |
|---|---|---|---|---|---|
| P1 | **Account and sign-in** | User ID, username, email, password hash and salt, status, plan and feature flags, timestamps; session tokens with expiry | (b) contract | Hetzner | Until erasure. Session validity 30 days |
| P2 | **Email verification and password reset** | Email, hash of the one-time code, attempt count, expiry; pending registrations also hold a password hash and the preference and 18+ flags | (b) contract | Hetzner; Resend (address and message, including the code) | Code valid 15 minutes. Rows removed by the daily clean-up, 24 hours after expiry |
| P3 | **18+ eligibility** | `age_confirmed_18_plus` and time of confirmation. No date of birth or identity document | (f) legitimate interest, Section 3.1 | Hetzner | With the account |
| P4 | **Cloud Sync of learning data** | Vocabulary, meanings and examples the user enters, answers, results, progress, device ID, preferences | (b) contract | Hetzner | Until erasure |
| P5 | **AI features** (grading, reading, listening, enrichment, word lookup in context) | Words, meanings, sentences, language and level. No user ID, name, email, password, code or token is sent | (b) contract | Hetzner; OpenAI | Not stored in the server databases. OpenAI: Section 4 |
| P6 | **AI quota and cost control** | User ID, route, day, counts, request times | (f) legitimate interest: fair use and cost limits | Hetzner | 14-day rule, applied on later use and by the daily clean-up |
| P7 | **Abuse protection** | Hashes of IP address, email, username or user ID, with time | (f) legitimate interest: security | Hetzner | Longest window 24 hours. Older rows removed by the daily clean-up |
| P8 | **Service logs** | Time, method, path, status, error type. The app logs the proxy's address, not the visitor's. Caddy's own logs can hold IP addresses | (f) legitimate interest: security and fault finding | Hetzner | Account service log: 14 days. Older entries, other system logs and Caddy's own log: no period confirmed |
| P9 | **Backups and pre-upgrade archives** | Copies of P1–P4 data | (f) legitimate interest, supporting Article 32 | Hetzner | 14 newest scheduled snapshots; archives removed by hand after 30 days |
| P10 | **Data-subject requests** | Request type, status, time, user ID; emails and the private request log | (c) legal obligation | Hetzner; Zoho as the mailbox provider since 2026-12-26 (agreement pending, D4); Google while the earlier mailbox can still receive requests | Database row until erasure. Private log: 24 months after closure (D5, meaning awaiting confirmation) |
| P11 | **Erased-account identity records** | User ID and erasure times; short-lived hashed keys while an erasure is unfinished | (f) legitimate interest, Section 3.2 | Hetzner | Reviewed every 12 months |
| P12 | **Research preference** | `research_opt_in` and time | (a) consent, if research ever starts | Hetzner | With the account. No analytics exist, so nothing is processed for research |

**Notes**

- **P4 is under review for data minimization.** Synchronization starts automatically after sign-in and includes the exact incorrect answers, also those that waited offline. The Owner decided the product direction in [ADR-033](../decisions/ADR-033-automatic-sync-and-cross-device-mistakes.md). Whether each stored field is necessary, and how users are told before sign-in, is **open**. The D1 approval is not approval to keep raw answers.
- User IDs, quota counters and the hashed buckets are **pseudonymous personal data**, not anonymous data. The hashes have no secret key, so someone could test a guessed email or IP address against them.
- Learning text is free text. Users can type personal or sensitive details about themselves or others. The Privacy Notice should ask them not to.
- Operational alerts (Brevo, Telegram) carry service status and backup file names to the Owner. No user data was found in their source.
- **Desktop `v1.6.1` (and later releases up to `v1.8.0`) contacts some services directly from the user's computer**, so each sees the user's IP address: MyMemory (`api.mymemory.translated.net`, receives the word, phrase or sentence when no local dictionary entry is found), WikDict (dictionary download) and GitHub (update check). None of them receives account data. None is in the Owner's list of agreements: decision D3.
- Practice records, sentence history and guest data stay on the user's device. Server erasure does not remove them.

**Security measures (source):** HTTPS through Caddy, backend on loopback only; `scrypt` password hashes (older accounts PBKDF2 until changed); one-time codes stored as keyed hashes with 5 attempts; rate limits; sessions revoked on password reset; server-side secrets in a `0600` file; `0600` backups; separate service users; retryable erasure with an identity ledger. **Known limits:** session tokens are stored unhashed, there is no off-site backup, and backups are not encrypted by the application.

## 3. Legitimate-interest assessments

> **Position:** both approved by the Owner on 2026-12-22 (D1, D2). Independent legal review is outstanding for both. "Proposed result" below is the text that was approved.

Method: EDPB Guidelines 1/2024, [version 2.0, 10 November 2026](https://www.edpb.europa.eu/system/files/2026-11/edpb_guidelines_202401_legitimateinterest_v2_en.pdf): a legitimate interest, necessity, and a balance against the person's interests. The document required sign-off before registration opened; the Owner's approval is dated the day before.

### 3.1 18+ attestation

| Test | Assessment |
|---|---|
| **Interest** | Offer the beta only to adults, and be able to show that each new user confirmed this |
| **Necessity** | One yes/no value and one time. Without a record, the rule cannot be shown to have been applied. Asking for a date of birth or an identity document would collect more, so both are refused (`400`) |
| **Impact and expectations** | Low. The question is asked openly at sign-up, the answer reveals only "adult", and it is not used for profiling or shared |
| **Safeguards** | Strict server-side check, no birth data, deleted with the account |
| **Limits** | A self-declaration does not prove age. Accounts from before PR #51 have no confirmation recorded (`0`) and must not be described as confirmed |
| **Proposed result** | The interest is not overridden. If a user is found to be under 18, close and erase the account |
| **Review** | Every 12 months, or when the age rule or sign-up flow changes |

### 3.2 Minimal erased-account identity records

**Records:** `erased_user_ids` and `last_allocated_user_id` in `accounts.db`; `accounts.identity-ledger.json`; the receipt `erased_user:<id>` in `auth_limits.db`; `erasure_journal` only while an erasure is unfinished. They hold a number and times, never a name, email or a hash of either once the erasure is complete.

| Test | Assessment |
|---|---|
| **Interest** | Never give an old user ID to a new person, which could show them someone else's data; and erase a person again if an older backup is restored |
| **Necessity** | A highest-ID counter alone prevents reuse, but cannot tell which accounts to erase again after a restore. Keeping an email or its hash would be more intrusive. The time is needed to decide whether restored rate-limit rows predate the erasure |
| **Impact and expectations** | Very low. The number has no meaning outside this service and is not used for contact, analytics or decisions. People may not expect any record after erasure, so the Privacy Notice and the erasure reply must say it |
| **Safeguards** | Minimal fields, `0600` file, service-only access, no other use |
| **Remaining link** | The number can still be linked to a person through an older snapshot or the private request log. Treat it as personal data |
| **Proposed result** | The interest is not overridden, and keeping the record serves the erased person. The legal reviewer must confirm the ground for keeping it after an erasure request (Article 17(1)(c) and 17(3)): decision D2 |
| **Objection (Art. 21)** | Assess each one individually and record the reasons. The burden of showing compelling grounds is on the controller |

**Periodic retention review (every 12 months; first by 2027-12-22; also after a restore, an architecture change or an objection).** Record in the private register: number of records; whether any snapshot or archive could still bring an erased account back; whether fewer fields would do; result and date.

**The review never deletes or edits the ledger, the erased IDs or the high-water mark.** Any reduction is a product change that needs Owner and Tech Lead approval and must keep account IDs non-reusable ([invariants.md](../invariants.md)).

## 4. Provider and transfer checklist

> **Status 2026-12-25:** the Owner sent enquiries to OpenAI, Resend and MyMemory / Translated. **Answers are pending; nothing below is closed by sending them.** The correspondence stays in the Owner's private records.

**Three different things. Never report one as another.**

1. **Agreement:** a data processing agreement exists (Article 28).
2. **Transfer mechanism:** the agreement names an adequacy decision (Article 45) or Standard Contractual Clauses, SCCs (Article 46).
3. **Transfer-impact assessment (TIA):** the controller has assessed the law and practice of the destination for this data and recorded the result.

| | Hetzner | OpenAI | Resend |
|---|---|---|---|
| Role and data | Hosting; P1–P11 server data | AI requests (P5) | Verification and reset emails (P2) |
| 1. Agreement | Obtained (Owner) | Obtained (Owner) | Obtained (Owner) |
| 2. Mechanism in the provider's **public** terms | EU locations: server data processed only in the EU ([Hetzner](https://docs.hetzner.com/general/company-and-policy/data-protection-at-hetzner)) | EEA customers contract with OpenAI Ireland Ltd.; onward transfers under SCCs or an adequacy decision ([DPA](https://openai.com/policies/data-processing-addendum/)) | Processing mainly in the US; SCCs, and the provider states Data Privacy Framework (DPF) certification ([DPA](https://resend.com/legal/dpa)) |
| Mechanism confirmed in the Owner's own copy | **OPEN** | **OPEN** | **OPEN** |
| 3. TIA | Expected not to be needed if EU-only is confirmed. **OPEN** | **NOT COMPLETED** | **NOT COMPLETED** |
| Provider retention (public) | Set by the controller | Abuse-monitoring logs up to 30 days by default, longer in listed cases ([docs](https://developers.openai.com/api/docs/guides/your-data)) | Email content and logs 30 days on standard plans ([page](https://resend.com/security/gdpr)) |

- **Resend's "EU" region is only a sending region.** Resend states that `eu-west-1` controls routing and that stored data, including message content, is in the **United States**. Never write that Resend keeps this data in the EU.
- **OpenAI:** data sharing is disabled (Owner) and `store=false` is sent (source). Neither stops abuse-monitoring retention. **Zero Data Retention is not in place and must not be claimed.**
- **DPF:** the EU–US adequacy decision was upheld by the EU General Court on 3 September 2025 (T-553/23) and an appeal was reported pending in 2026 ([overview](https://europeanmartech.eu/blog/eu-us-data-privacy-framework-2026-status), secondary source). Its status was to be checked again before launch; no such check is recorded.

**To complete for OpenAI and Resend (Owner, evidence kept privately):**

- [ ] Contracting entity, version and date in the Owner's own copy match the public terms.
- [ ] Transfer mechanism, and SCC module where used, written down.
- [ ] If relying on DPF: active listing for the exact legal entity and data type checked on the official DPF list, with date.
- [ ] If relying on SCCs: TIA written, covering destination, data, access laws and practice, extra measures and conclusion.
- [ ] Sub-processor list saved, and change notices sent to a mailbox that is read.
- [ ] Provider retention, deletion and breach-notice terms recorded.
- [ ] Repeated every 12 months and whenever a provider, region, plan or adequacy decision changes.

For Hetzner: confirm the `fsn1` location and the sub-processor list in the Owner's copy, and that no snapshot or volume is kept outside the EU.

## 5. Decisions

Position on 2026-12-27. An Owner approval or decision is a decision of the controller. It is **not** an independent legal review, and it is not approval of processing identified later or of keeping raw answers.

| # | Decision | Status | What is recorded, and what is left |
|---|---|---|---|
| D1 | Legal bases in Section 2 and the 18+ assessment in 3.1 | **OWNER-APPROVED** 2026-12-22 | Left: independent legal review |
| D2 | Minimal erased-account identity records (3.2) | **OWNER-APPROVED** 2026-12-22, with periodic review | Left: independent legal review of the ground after an erasure request. First review by 2027-12-22 |
| D3 | MyMemory, WikDict and GitHub, which the Desktop app contacts directly | **OPEN** | MyMemory: the Owner allows it only with the user's explicit opt-in (record below). Provider answer and legal assessment pending. WikDict and GitHub: nothing decided. Recommendation: name all three in the Privacy Notice and have the role question reviewed |
| D4 | Privacy mailbox | **OPEN** | The Owner chose **Zoho Mail** (`privacy@`, `support@` and `contact@langstudyguard.com`), and the public website uses these addresses since 2026-12-26. **The Zoho data processing agreement is pending.** The earlier personal Gmail mailbox has to stay monitored for now, because older emails and the deployed backend point to it, so Google can still receive requests. The backend change (PR #74) is merged but **not deployed**. Left: the agreement, the deployment, and a decision on when to stop using the earlier mailbox and what happens to the mail in it |
| D5 | How long to keep the private request and incident logs | **OWNER-DECIDED** 2026-12-22 | A minimal log, kept 24 months after closure. An exception needs a recorded reason. **Awaiting the Owner's confirmation:** whether this means removal at 24 months or keeping for at least 24 months. Left: that answer, and check that the private log is kept and removed this way |
| D6 | Unused accounts | **OWNER-DECIDED** 2026-12-22 | Manual review after 12 months without activity. The person is told at least 30 days before a planned deletion. No automatic deletion. Left: a tested way to find inactive accounts (the account database has no "last used" field), the message, and the first review |
| D7 | Older accounts without an 18+ confirmation | **OWNER-DECIDED** 2026-12-22 | Handled separately, one by one. A confirmation is never recorded retroactively: the stored `0` stays until the person really confirms. Left: carry it out and record it privately |
| D8 | Transfers, provider agreements, subprocessors and safeguards (Section 4) | **OPEN** | The recommendation was to finish this before registration opened. Registration opened on 2026-12-23 with it open. Enquiries sent to OpenAI and Resend, answers pending. Zoho has to be added to the provider checklist in Section 4 |
| D9 | Retention gaps in [GDPR_OPERATIONS.md](../procedures/GDPR_OPERATIONS.md) Section 1.3 | **TECHNICAL PART DEPLOYED** | History: deferred by the Owner on 2026-12-22, then authorized and deployed from the same day. Left: the residual points listed there |

### D3 record: MyMemory (Owner, 2026-12-26)

**Owner decision: `MYMEMORY_ENABLED_WITH_EXPLICIT_USER_OPT_IN`.** It replaces the Tech Lead's earlier instruction of the same day to keep online lookups blocked until the provider answers.

| Question | Position |
|---|---|
| Provider, operational decision | **ENABLED CONDITIONALLY.** Temporary permission of the Owner. It can be switched off in the source code |
| User permission, default | **OFF**, for new, existing and Guest users. Nobody gets it automatically |
| Legal assessment | **PENDING** |
| Provider clarification | **PENDING** |
| D3 | **OPEN** |

- A request needs both the operational permission **and** the user's own permission, for that account, device and sign-in. The user must have asked for the translation, and nothing suitable may be saved on the PC. Neither permission says that the provider was assessed or complies with the GDPR.
- No sample words, no background requests, and no automatic resend after a refusal or withdrawal. A withdrawal does not delete what was already sent.
- **Not live.** The behaviour is in PR [#73](https://github.com/nguyenthaibinh19/EnglishApp/pull/73), merged on 2026-12-27 and **not released**. [Design](D3-ONLINE-TRANSLATION.md). Released versions up to v1.8.0 send a lookup without asking first.
- **Saved translations.** Released versions share them between Guest and all accounts of one Windows user. The Owner decided on 2026-12-26 to keep new ones **apart for each person** and to let learners delete them. This is in PR [#75](https://github.com/nguyenthaibinh19/EnglishApp/pull/75), merged on 2026-12-27 and not released. It has to be in the same release as #73.
- **Limits that stay after PR #75 (compatibility and privacy).** The old shared translations do not say who looked them up. They stay readable for everybody on that Windows account, are not given to an account, and are deleted only when a learner chooses it. The files are not encrypted, so somebody with the same Windows account can still open them.

**Correction:** the 2026-12-25 version of this table listed D5, D6 and D7 as open because no record of the decision had been found. The Tech Lead's task file of 2026-12-26 supplied it.

Engineering follow-up from the L1 privacy audit: [roadmap.md](../roadmap.md), "Privacy follow-up".
