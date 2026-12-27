"""Write bundled_secrets.json for an EXE build.

The file may contain the account-server URL. It must not contain an emergency
password, an API key, a session token, or any other value from the developer
environment. The result is not committed.

A production build accepts only ``PRODUCTION_SERVER_URL``, exactly as written there.
The ``.spec`` files of the production channel check the files again just before they are
packaged, so an old or hand-made file cannot get into the EXE either.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from urllib.parse import urlparse

from dotenv import dotenv_values

PRODUCTION_SERVER_URL = "https://langstudyguard.com"

KNOWN_PRODUCTION_HOSTS = {
    "langstudyguard.com",
    "www.langstudyguard.com",
    "api.langstudyguard.com",
    "account.langstudyguard.com",
}

ALLOWED_KEYS = frozenset({"account_server_url"})


def _host(url: str) -> str:
    parsed = urlparse(url if "://" in url else "http://" + url)
    return (parsed.hostname or "").strip().lower()


def _is_production_host(host: str) -> bool:
    host = host.rstrip(".")
    if host in KNOWN_PRODUCTION_HOSTS:
        return True
    return host.endswith(".langstudyguard.com")


def release_payload(values: dict, channel: str) -> dict:
    """Build the non-secret release document from environment values."""
    payload = {}
    server = str((values or {}).get("ACCOUNT_SERVER_URL") or "").strip()
    if channel in ("staging", "development"):
        forced = "http://127.0.0.1:8765"
        if server:
            host = _host(server)
            if _is_production_host(host) or host not in {"127.0.0.1", "localhost", "::1"}:
                print(
                    f"CANH BAO: bo qua ACCOUNT_SERVER_URL ({host}); "
                    f"channel={channel} dung {forced}"
                )
                payload["account_server_url"] = forced
            else:
                payload["account_server_url"] = server
        else:
            payload["account_server_url"] = forced
    else:
        assert_production_server(server)
        payload["account_server_url"] = server
    assert_release_config(payload)
    return payload


def assert_production_server(url) -> None:
    """Refuse everything but the one production address.

    The whole text is compared, so another scheme, host, port, path, query or login part
    cannot pass. The refused value is not shown: it can contain a password.
    """
    if url != PRODUCTION_SERVER_URL:
        raise ValueError(
            "production build refused: ACCOUNT_SERVER_URL must be exactly "
            f"{PRODUCTION_SERVER_URL}"
        )


def assert_production_bundle(folder: str) -> None:
    """Check the two files that a production EXE takes from ``folder``."""

    def read(name: str):
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, ValueError):
            raise ValueError(f"production build refused: no usable {name}") from None

    payload = read("bundled_secrets.json")
    assert_release_config(payload)
    assert_production_server(payload.get("account_server_url"))
    manifest = read("build_manifest.json")
    if not isinstance(manifest, dict) or manifest.get("channel") != "production":
        raise ValueError("production build refused: build_manifest.json has another channel")
    if not re.fullmatch(r"[0-9a-f]{40}", str(manifest.get("commit_sha"))):
        raise ValueError("production build refused: build_manifest.json names no commit")


def assert_release_config(payload: dict) -> None:
    """Reject any key other than the account-server URL."""
    if not isinstance(payload, dict):
        raise ValueError("release configuration must be an object")
    extra = set(payload) - ALLOWED_KEYS
    if extra:
        raise ValueError("release configuration contains a forbidden key")
    url = payload.get("account_server_url", "")
    if url and not isinstance(url, str):
        raise ValueError("account server URL must be text")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--channel",
        default="production",
        choices=("development", "staging", "production"),
    )
    parser.add_argument("--output", default="bundled_secrets.json")
    args = parser.parse_args(argv)

    # A failed run must not leave the file of an earlier build behind.
    if os.path.lexists(args.output):
        os.remove(args.output)
    try:
        values = dotenv_values(".env")
    except (OSError, UnicodeDecodeError):
        print("Khong doc duoc .env.")
        return 1
    try:
        payload = release_payload(values, args.channel)
    except ValueError as error:
        print(str(error))
        return 1
    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)
        handle.write("\n")
    print(f"Da ghi cau hinh phat hanh, khong co mat khau khan cap (channel={args.channel}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
