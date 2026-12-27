"""Start/stop the in-app account sync worker from the Windows UI shell."""

from __future__ import annotations

from typing import Callable, Optional

import config
from account_local_store import SyncStatusSnapshot
from account_sync_engine import start_for_session, stop_active


def maybe_start_account_sync(
    *,
    on_status: Optional[Callable[[SyncStatusSnapshot], None]] = None,
    data_root: Optional[str] = None,
    poll_seconds: float = 60.0,
):
    """Start background sync when a signed-in session and server URL exist.

    No-op for guest. Never uploads machine-global guest files.
    Fail closed when environment identity forbids network writes.
    Waits until this account has seen what is synced (``sync_notice``).

    Phase 20.3B note (F4 — behavior preserved, not redesigned):
    After successful authentication outside the guest-trial boundary
    (local-candidate / isolated 20d2 / network-refused 20d3), callers such as
    login commit, setup wizard, and frozen startup may invoke this helper
    automatically. Production-connected RC is **not** a guest trial, so a
    successful login can start account sync and authorized server reads/writes
    immediately. Future connected-smoke procedures must use a dedicated test
    account and explicitly distinguish those server operations. This helper does
    not add a second Owner gate.
    """
    import app_environment

    # Unified guest-trial boundary: local-candidate, isolated 20d2, network-refused 20d3.
    try:
        from learning_runtime import trial_guest_boundary_active

        if trial_guest_boundary_active():
            stop_active()
            return None
    except Exception:
        pass

    token = config.account_token()
    if not token:
        stop_active()
        return None
    base_url = str(getattr(config, "ACCOUNT_SERVER_URL", "") or "").strip()
    if not base_url:
        return None
    identity = app_environment.get_identity()
    if getattr(identity, "local_candidate", False) or getattr(identity, "isolated_rc", False):
        stop_active()
        return None
    if not identity.network_writes_allowed:
        stop_active()
        return None
    if app_environment.validate_backend_for_identity(identity, base_url):
        stop_active()
        return None
    user_id = config.account_user_id()
    if user_id < 1:
        try:
            import account_client

            epoch = config.account_auth_epoch()
            info = account_client.session_user()
            if config.account_auth_epoch() != epoch:
                return None  # the answer is about an earlier sign-in
            user_id = int(info.get("user_id") or 0)
            if user_id > 0:
                username = str(
                    info.get("username")
                    or config._read_settings().get("account_username")
                    or ""
                )
                config.save_account(username, token, user_id=user_id)
        except Exception:
            return None
    if user_id < 1:
        return None
    import sync_notice

    if sync_notice.due(user_id):
        # The account's changes wait in its own database until the notice was shown.
        stop_active()
        return None
    return start_for_session(
        user_id=user_id,
        token=token,
        base_url=base_url,
        data_root=data_root,
        on_status=on_status,
        poll_seconds=poll_seconds,
    )
