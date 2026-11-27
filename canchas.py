#!/usr/bin/env python3
"""List GEBA tennis courts available for a 90-minute time slot."""

from __future__ import annotations

import argparse
import os
import sys

from geba_tennis import (
    DEFAULT_CLIENT_KEY,
    DEFAULT_TOKEN,
    DEFAULT_USER_ID,
    GebaError,
    authorization_header,
    generate_slots,
    get_available_courts,
    parse_slots,
    print_courts,
    validate_date,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Show courts available for a 90-minute GEBA tennis slot."
    )
    parser.add_argument(
        "--date",
        required=True,
        type=validate_date,
        help="date in YYYY-MM-DD format",
    )
    time_group = parser.add_mutually_exclusive_group()
    time_group.add_argument(
        "--start",
        metavar="HHMM",
        help="start time; defaults to 1500",
    )
    time_group.add_argument(
        "--slots",
        help="explicit slots, for example 0830,0900,0930",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("GEBA_TOKEN", DEFAULT_TOKEN),
        help="session token; defaults to GEBA_TOKEN or the captured value",
    )
    parser.add_argument(
        "--client-key",
        default=os.environ.get("GEBA_CLIENT_KEY", DEFAULT_CLIENT_KEY),
        help="client key; defaults to GEBA_CLIENT_KEY or the captured value",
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
    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero")

    try:
        slots = parse_slots(args.slots) if args.slots else generate_slots(args.start or "1500")
        auth_header = authorization_header(args.token, args.client_key, args.user_id)
        print(
            f"Consultando {args.date}, bloque {','.join(slots)} "
            f"({slots[0][:2]}:{slots[0][2:]} por 90 minutos)..."
        )
        available = get_available_courts(
            args.date, slots, auth_header, args.timeout
        )
        print_courts(available)
        return 0
    except (GebaError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
