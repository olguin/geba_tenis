#!/usr/bin/env python3
"""Search GEBA reservation users by name."""

from __future__ import annotations

import argparse
import json
import os
import sys

from geba_tennis import (
    DEFAULT_CLIENT_KEY,
    DEFAULT_TOKEN,
    DEFAULT_USER_ID,
    GebaError,
    authorization_header,
    player_search_url,
    search_players,
)


def parse_name(parameter: str) -> str:
    """Accept either a plain name or the requested name=VALUE form."""
    value = parameter.removeprefix("name=").strip()
    if not value:
        raise ValueError("name cannot be empty")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Search GEBA players available for tennis reservations."
    )
    parser.add_argument(
        "name_parameter",
        nargs="?",
        help='player name in the form name="mariano barbieri"',
    )
    parser.add_argument(
        "--name",
        dest="name_option",
        help="player name; alternative to the name=VALUE form",
    )
    parser.add_argument(
        "--page",
        type=int,
        default=0,
        help="result page sent as qpage (default: 0)",
    )
    parser.add_argument(
        "--secret-key",
        "--client-key",
        dest="secret_key",
        default=os.environ.get(
            "GEBA_SECRET_KEY",
            os.environ.get("GEBA_CLIENT_KEY", DEFAULT_CLIENT_KEY),
        ),
        help="clientKey value; defaults to the captured secret/client key",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("GEBA_TOKEN", DEFAULT_TOKEN),
        help="session token; defaults to GEBA_TOKEN or the captured token",
    )
    parser.add_argument(
        "--user-id",
        default=os.environ.get("GEBA_USER_ID", DEFAULT_USER_ID),
        help="user ID; defaults to GEBA_USER_ID or the captured value",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="HTTP timeout in seconds (default: 15)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.name_parameter and args.name_option:
        parser.error("provide either name=VALUE or --name, not both")
    if not args.name_parameter and not args.name_option:
        parser.error('provide a player name, for example name="mariano barbieri"')
    if args.page < 0:
        parser.error("--page cannot be negative")
    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero")

    try:
        name = parse_name(args.name_option or args.name_parameter)
        auth_header = authorization_header(
            args.token, args.secret_key, args.user_id
        )
        players = search_players(
            name,
            auth_header,
            page=args.page,
            timeout=args.timeout,
        )
        print(json.dumps(players, ensure_ascii=False, indent=2))
        return 0
    except (GebaError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
