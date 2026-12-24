"""Technical details for a support request. Learners do not need these to study."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

import app_environment
import config
import distribution


def support_info_text() -> str:
    """Non-sensitive identity, account and sync facts. No token, no password."""
    import account_session

    sync_label, sync_detail = account_session.describe_cloud_sync()
    account = "(guest)"
    if account_session.is_signed_in():
        username = str(config._read_settings().get("account_username") or "").strip()
        user_id = config.account_user_id()
        account = username or "(signed in)"
        if user_id:
            account = f"{account} (id {user_id})"
    details = app_environment.environment_details(
        identity=config.environment_identity(),
        backend_url=str(config.ACCOUNT_SERVER_URL or ""),
        data_directory=config.data_dir(),
        account_label=account,
        cloud_sync_label=sync_label,
        cloud_sync_detail=sync_detail,
    )
    lines = [
        f"Application version: {details['application_version']}",
        f"Build channel: {details['build_channel']}",
        f"Installed from: {'Microsoft Store' if distribution.is_store() else 'direct download'}",
        f"Git commit SHA: {details['git_commit_sha']}",
        f"Runtime environment: {details['runtime_environment']}",
        f"Backend host: {details['backend_host']}",
        f"Data directory: {details['data_directory']}",
        f"Logged-in account: {details['logged_in_account']}",
        f"Cloud Sync status: {details['cloud_sync_status']}",
        f"Cloud Sync detail: {details['cloud_sync_detail']}",
        f"Network writes allowed: {details['network_writes_allowed']}",
    ]
    if details.get("identity_error"):
        lines.append(f"Identity error: {details['identity_error']}")
    return "\n".join(lines)


def show_support_info(parent: tk.Misc) -> None:
    intro = config.ui(
        "Gửi thông tin này khi bạn cần hỗ trợ.",
        "Include this when you ask for help.",
    )
    messagebox.showinfo(
        config.ui("Thông tin hỗ trợ", "Support details"),
        f"{intro}\n\n{support_info_text()}",
        parent=parent,
    )
