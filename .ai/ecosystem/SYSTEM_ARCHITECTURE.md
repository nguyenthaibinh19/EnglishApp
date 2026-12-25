# System architecture (ecosystem view)

High-level only. Repo-local `architecture.md` files own subsystem detail.

## Confirmed components

```text
Windows desktop client (EnglishApp)
        |
        | HTTPS /api/*
        v
Account server on Hetzner VPS (EnglishApp deploy tree)
        |
        | domain langstudyguard.com (account/API traffic today)
        v
Learners / installed clients

Public website (langstudyguard-web) — separate repo, static site
        |
        | conceptual product metadata only (no runtime import from App)
        v
Future public download/marketing surface (deployed later by the Owner)
```

## Ownership

| Concern | Owner repository |
|---|---|
| Desktop study lock, local DBs, updater client | App |
| Account server, VPS units, health monitoring, off-box backup design | App |
| Marketing site, download portal UX, static legal drafts | Web |
| Local AI runtime / eval / datasets | AI (`langstudyguard-ai`, private; exists) |
| Cross-repo governance docs | App `.ai/ecosystem/` |

## Explicit non-claims

- Web does **not** import App Python modules or production databases.
- AI repository **exists** but no App↔AI or Web↔AI technical integration is implemented or accepted.
- Website deployment to production DNS/Cloudflare/Caddy is **not** authorized by this document. The Owner authorized and carried it out separately ([deployment_state.md](../deployment_state.md)).
- Off-box Google Drive backup remains **NOT CONFIGURED**; Cloud Sync is **on** in production ([deployment_state.md](../deployment_state.md)).
- Repository existence is not the same as ACCEPTED, MERGED, or DEPLOYED product milestones.

## Integration discipline

Implemented vs planned edges are listed in [INTEGRATION_MATRIX.md](INTEGRATION_MATRIX.md).  
Shared contracts are listed in [CONTRACT_REGISTRY.md](CONTRACT_REGISTRY.md).

Any new cross-repo edge requires: contract entry, compatibility validation, System Leader review, and Product Owner approval for breaking changes.
