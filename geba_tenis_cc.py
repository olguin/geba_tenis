#!/usr/bin/env python3
"""GEBA tennis booking CLI configured for Clara Comar."""

from __future__ import annotations

import argparse
import sys

import geba_tennis


BOOKER = {
    "id": "3964",
    "nombre": "Clara Comar",
    "avatar": (
        "2020/09/28/1405/"
        "18ea6c3d2102bf016f2dfe88595aab28979402d0d20fb0f8ded281a8b8687ab9.jpg"
    ),
    "avatar_min": "2020/09/28/1405/sizes/min.jpg",
}

BOOKER_NAME = BOOKER["nombre"]
DEFAULT_USER_ID = BOOKER["id"]


def normalize_cc_args(argv: list[str]) -> list[str]:
    """Normalize convenient credential assignment forms for the shared CLI."""
    normalized: list[str] = []
    for argument in argv:
        if argument.startswith("secret_key="):
            normalized.append(
                f"--client-key={argument.removeprefix('secret_key=')}"
            )
        elif argument == "--secret-key":
            normalized.append("--client-key")
        elif argument.startswith("--secret-key="):
            normalized.append(
                f"--client-key={argument.removeprefix('--secret-key=')}"
            )
        elif argument.startswith("token="):
            normalized.append(f"--token={argument.removeprefix('token=')}")
        else:
            normalized.append(argument)
    return normalized


def require_explicit_credentials(argv: list[str]) -> None:
    """Require non-empty client-key and token options on every invocation."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--client-key", required=True)
    parser.add_argument("--token", required=True)
    credentials, _ = parser.parse_known_args(argv)
    if not credentials.client_key.strip():
        parser.error("--client-key/secret_key cannot be empty")
    if not credentials.token.strip():
        parser.error("--token cannot be empty")


def main(argv: list[str] | None = None) -> int:
    raw_argv = sys.argv[1:] if argv is None else argv
    normalized = normalize_cc_args(raw_argv)
    if "-h" in normalized or "--help" in normalized:
        return geba_tennis.main(normalized)
    require_explicit_credentials(normalized)

    # The authenticated booker is implicit in the reservation POST. The API
    # receives her ID in X-Authorization and her name in the message field.
    geba_tennis.BOOKER_NAME = BOOKER_NAME
    normalized.append(f"--user-id={DEFAULT_USER_ID}")
    return geba_tennis.main(normalized)


if __name__ == "__main__":
    raise SystemExit(main())
