#!/usr/bin/env python3
"""Check GEBA tennis-court availability and reserve an available court."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date as date_type
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


BASE_URL = "https://geba.appfive.com.ar"
ACTIVITY_ID = "29"
API_KEY = "mobile"
DEFAULT_CLIENT_KEY = (
    "adad9e1c91a7e0f63a139458941b1c66f1346564fdb037d2fa94f399aeccfab7"
)
DEFAULT_USER_ID = "6342"
DEFAULT_TOKEN = (
    "273d027edb7d29e87950a7d88075109bd41d8cd98f00b204e9800998ecf8427e"
)

BOOKER_NAME = "JUAN PABLO OLGUIN"
PLAYERS = [
    {
        "id": "10509",
        "nombre": "Nicolas Caruso",
        "avatar": None,
        "avatar_min": None,
    },
    {
        "id": "8614",
        "nombre": "Joaquín Ordoñez",
        "avatar": (
            "2021/02/06/2742/"
            "dcb32dc87dc56ca4091996a75f6fac9f8056a83975b6100bf01ee91d2c893309.jpg"
        ),
        "avatar_min": "2021/02/06/2742/sizes/min.jpg",
    },
    {
        "id": "1313",
        "nombre": "Daniel Sher",
        "avatar": None,
        "avatar_min": None,
    },
]


class GebaError(RuntimeError):
    """An error returned while communicating with the GEBA API."""


def parse_hhmm(value: str) -> int:
    """Return minutes since midnight for a half-hour-aligned HHMM value."""
    if not re.fullmatch(r"\d{4}", value):
        raise ValueError(f"invalid time {value!r}; expected HHMM, for example 1500")

    hours = int(value[:2])
    minutes = int(value[2:])
    if hours > 23 or minutes not in (0, 30):
        raise ValueError(
            f"invalid time {value!r}; GEBA slots must fall on :00 or :30"
        )
    return hours * 60 + minutes


def format_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}{minutes % 60:02d}"


def generate_slots(start: str) -> list[str]:
    """Generate the three 30-minute blocks used for a 90-minute booking."""
    start_minutes = parse_hhmm(start)
    if start_minutes + 90 > 24 * 60:
        raise ValueError("a 90-minute reservation cannot cross midnight")
    return [format_hhmm(start_minutes + offset) for offset in (0, 30, 60)]


def parse_slots(value: str) -> list[str]:
    """Parse an explicit comma-separated sequence of three consecutive slots."""
    slots = [item.strip() for item in value.split(",") if item.strip()]
    if len(slots) != 3:
        raise ValueError("--slots must contain exactly three values")

    minutes = [parse_hhmm(slot) for slot in slots]
    if minutes[1] - minutes[0] != 30 or minutes[2] - minutes[1] != 30:
        raise ValueError("--slots values must be consecutive 30-minute blocks")
    if minutes[0] + 90 > 24 * 60:
        raise ValueError("a 90-minute reservation cannot cross midnight")
    return slots


def validate_date(value: str) -> str:
    try:
        date_type.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "date must use YYYY-MM-DD format"
        ) from exc
    return value


def authorization_header(
    token: str, client_key: str, user_id: str
) -> str:
    return json.dumps(
        {
            "apiKey": API_KEY,
            "clientKey": client_key,
            "userId": user_id,
            "token": token,
        },
        separators=(",", ":"),
    )


def request_json(
    method: str,
    url: str,
    auth_header: str,
    *,
    payload: dict[str, Any] | None = None,
    timeout: float = 15.0,
) -> dict[str, Any]:
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    request = Request(
        url,
        data=body,
        method=method,
        headers={
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "X-Authorization": auth_header,
            "User-Agent": "geba-tennis-cli/1.0",
        },
    )

    try:
        with urlopen(request, timeout=timeout) as response:
            raw_body = response.read().decode("utf-8")
    except HTTPError as exc:
        raw_body = exc.read().decode("utf-8", errors="replace")
        raise GebaError(f"GEBA returned HTTP {exc.code}: {raw_body}") from exc
    except URLError as exc:
        raise GebaError(f"could not reach GEBA: {exc.reason}") from exc

    try:
        result = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise GebaError(f"GEBA returned invalid JSON: {raw_body}") from exc
    if not isinstance(result, dict):
        raise GebaError("GEBA returned an unexpected JSON value")
    return result


def player_search_url(name: str, page: int = 0) -> str:
    query = urlencode(
        {"qpage": page, "buscar": name},
        quote_via=quote,
    )
    return f"{BASE_URL}/api/v1/usuarios/reservas/?{query}"


def search_players(
    name: str,
    auth_header: str,
    *,
    page: int = 0,
    timeout: float = 15.0,
) -> list[dict[str, Any]]:
    request = Request(
        player_search_url(name, page),
        method="GET",
        headers={
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "X-Authorization": auth_header,
            "User-Agent": "geba-tennis-cli/1.0",
        },
    )

    try:
        with urlopen(request, timeout=timeout) as response:
            raw_body = response.read().decode("utf-8")
    except HTTPError as exc:
        raw_body = exc.read().decode("utf-8", errors="replace")
        raise GebaError(f"GEBA returned HTTP {exc.code}: {raw_body}") from exc
    except URLError as exc:
        raise GebaError(f"could not reach GEBA: {exc.reason}") from exc

    try:
        result = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise GebaError(f"GEBA returned invalid JSON: {raw_body}") from exc
    if not isinstance(result, list) or not all(
        isinstance(player, dict) for player in result
    ):
        raise GebaError("GEBA returned an unexpected player-search response")
    return result


def parse_player_names(value: str) -> list[str]:
    """Parse exactly three comma-separated player names."""
    raw_value = value.removeprefix("players=")
    names = [re.sub(r"\s+", " ", item.strip()) for item in raw_value.split(",")]
    if len(names) != 3 or any(not name for name in names):
        raise ValueError(
            "players must contain exactly three non-empty names separated by commas"
        )
    if any(len(name.split()) < 2 for name in names):
        raise ValueError(
            "each player must include at least a first name and a surname"
        )
    return names


def parse_real_players(value: str) -> list[dict[str, Any]]:
    """Parse exactly three ID:Full Name player records without API searches."""
    raw_value = value.removeprefix("player_reales=")
    entries = raw_value.split(",")
    if len(entries) != 3 or any(not entry.strip() for entry in entries):
        raise ValueError(
            "player_reales must contain exactly three players separated by commas"
        )

    players: list[dict[str, Any]] = []
    for entry in entries:
        player_id, separator, raw_name = entry.strip().partition(":")
        player_id = player_id.strip()
        name = re.sub(r"\s+", " ", raw_name.strip())
        if not separator or not player_id or not name:
            raise ValueError(
                "each player_reales entry must use ID:Full Name format"
            )
        if not player_id.isdigit():
            raise ValueError(f"player ID {player_id!r} must contain only digits")
        if len(name.split()) < 2:
            raise ValueError(
                f"player {name!r} must include at least a first name and a surname"
            )
        players.append(
            {
                "id": player_id,
                "nombre": name,
                "avatar": None,
                "avatar_min": None,
            }
        )
    if len({player["id"] for player in players}) != 3:
        raise ValueError("player_reales must contain three different player IDs")
    return players


def resolve_players(
    names: list[str],
    auth_header: str,
    timeout: float,
) -> list[dict[str, Any]]:
    """Resolve each supplied name to exactly one GEBA player object."""
    resolved: list[dict[str, Any]] = []
    for name in names:
        matches = search_players(name, auth_header, timeout=timeout)
        if len(matches) != 1:
            raise GebaError(
                f"player search for {name!r} returned {len(matches)} results; "
                "expected exactly one"
            )
        match = matches[0]
        if not match.get("id") or not match.get("nombre"):
            raise GebaError(
                f"player search for {name!r} returned a result without id or nombre"
            )
        resolved.append(
            {
                "id": str(match["id"]),
                "nombre": str(match["nombre"]),
                "avatar": match.get("avatar"),
                "avatar_min": match.get("avatar_min"),
            }
        )
    return resolved


def get_available_courts(
    booking_date: str,
    slots: list[str],
    auth_header: str,
    timeout: float,
) -> list[dict[str, Any]]:
    query = urlencode(
        {
            "id": ACTIVITY_ID,
            "dia": booking_date,
            "horarios": ",".join(slots),
        }
    )
    url = f"{BASE_URL}/api/v1/reservas/{ACTIVITY_ID}/canchas/?{query}"
    response = request_json("GET", url, auth_header, timeout=timeout)

    if response.get("status") != "success":
        raise GebaError(
            f"availability request failed: {response.get('message') or response}"
        )

    data = response.get("data")
    courts = data.get("canchas") if isinstance(data, dict) else None
    if not isinstance(courts, list):
        raise GebaError("availability response does not contain data.canchas")

    return [
        court
        for court in courts
        if isinstance(court, dict) and str(court.get("reservada")) == "0"
    ]


def select_court(
    available: list[dict[str, Any]], requested: str | None
) -> dict[str, Any]:
    if not available:
        raise GebaError("no courts are available for the requested 90-minute slot")
    if requested is None:
        return available[0]

    for court in available:
        if requested in (str(court.get("denominacion")), str(court.get("id"))):
            return court
    raise GebaError(f"requested court {requested!r} is not available")


def booking_candidates(
    available: list[dict[str, Any]],
    minimum_court: int | None,
    retry: bool,
) -> list[dict[str, Any]]:
    """Return up to three available courts at or above the requested number."""
    if not available:
        raise GebaError("no courts are available for the requested 90-minute slot")

    numbered: list[tuple[int, dict[str, Any]]] = []
    for court in available:
        try:
            court_number = int(str(court["denominacion"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise GebaError(
                f"court has an invalid denominacion: {court!r}"
            ) from exc
        if minimum_court is None or court_number >= minimum_court:
            numbered.append((court_number, court))

    ordered = [court for _, court in sorted(numbered, key=lambda item: item[0])]
    if not ordered:
        raise GebaError(
            f"no available courts have number {minimum_court} or higher"
        )
    return ordered[:3] if retry else ordered[:1]


def make_booking_payload(
    booking_date: str,
    slots: list[str],
    court: dict[str, Any],
    players: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    booking_players = PLAYERS if players is None else players
    court_id = str(court["id"])
    court_name = str(court["denominacion"])
    start_display = f"{slots[0][:2]}:{slots[0][2:]}"
    player_names = ", ".join(
        [BOOKER_NAME, *(str(player["nombre"]) for player in booking_players)]
    )
    message = (
        "Actividad: Tenis\n"
        " Sede: San Martin\n"
        f" Cancha: {court_name}\n"
        f" Día: {booking_date}\n"
        f" Horario: {start_display}\n"
        " Duración: Dobles - 90 minutos\n"
        " \n"
        f" Jugadores: {player_names}"
    )

    return {
        "hora": slots,
        "cancha": court_id,
        "fecha": booking_date,
        "id": ACTIVITY_ID,
        "mensaje": message,
        "modo": "tenis",
        "jugadores": booking_players,
        "reserva_version": 6,
    }


def print_courts(courts: list[dict[str, Any]]) -> None:
    if not courts:
        print("Available courts: none")
        return
    formatted = ", ".join(
        f"{court.get('denominacion')} (id {court.get('id')})" for court in courts
    )
    print(f"Available courts: {formatted}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Check a 90-minute GEBA tennis slot and reserve the first available court. "
            "Unless --dry-run is used, this sends a real booking request."
        )
    )
    parser.add_argument(
        "--date",
        required=True,
        type=validate_date,
        help="reservation date in YYYY-MM-DD format",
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
        "--cancha",
        "--court",
        dest="cancha",
        type=int,
        metavar="NUMBER",
        help=(
            "minimum displayed court number; start with the first available "
            "court at or above it"
        ),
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
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="check availability and print the POST payload without booking",
    )
    parser.add_argument(
        "--retry",
        action="store_true",
        help=(
            "if a booking POST is explicitly rejected, immediately try the next "
            "available court, up to three courts total"
        ),
    )
    parser.add_argument(
        "--players",
        metavar="NAMES",
        help=(
            "exactly three comma-separated player names; each name is resolved "
            "through the player-search GET"
        ),
    )
    parser.add_argument(
        "--player-reales",
        metavar="PLAYERS",
        help=(
            "exactly three players in ID:Full Name format; use these values "
            "directly without player-search requests"
        ),
    )
    return parser


def normalize_cli_args(argv: list[str]) -> list[str]:
    """Accept assignment-style parameters in addition to standard options."""
    normalized: list[str] = []
    for argument in argv:
        if argument.startswith("cancha="):
            normalized.append(f"--cancha={argument.removeprefix('cancha=')}")
        elif argument.startswith("players="):
            normalized.append(f"--players={argument.removeprefix('players=')}")
        elif argument.startswith("player_reales="):
            normalized.append(
                f"--player-reales={argument.removeprefix('player_reales=')}"
            )
        else:
            normalized.append(argument)
    return normalized


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    raw_argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(normalize_cli_args(raw_argv))
    if args.players is not None and args.player_reales is not None:
        parser.error("players= and player_reales= cannot be used together")
    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero")

    try:
        slots = parse_slots(args.slots) if args.slots else generate_slots(args.start or "1500")
        auth_header = authorization_header(args.token, args.client_key, args.user_id)
        booking_players = PLAYERS
        if args.player_reales is not None:
            booking_players = parse_real_players(args.player_reales)
            print(
                "Using supplied players: "
                + ", ".join(
                    f"{player['nombre']} (id {player['id']})"
                    for player in booking_players
                )
            )
        elif args.players is not None:
            requested_player_names = parse_player_names(args.players)
            print(
                "Resolving players: " + ", ".join(requested_player_names) + "..."
            )
            booking_players = resolve_players(
                requested_player_names, auth_header, args.timeout
            )
            print(
                "Resolved players: "
                + ", ".join(
                    f"{player['nombre']} (id {player['id']})"
                    for player in booking_players
                )
            )

        print(
            f"Checking {args.date} at {','.join(slots)} "
            f"({slots[0][:2]}:{slots[0][2:]} for 90 minutes)..."
        )
        available = get_available_courts(
            args.date, slots, auth_header, args.timeout
        )
        print_courts(available)
        candidates = booking_candidates(available, args.cancha, args.retry)
        if args.dry_run:
            court = candidates[0]
            payload = make_booking_payload(
                args.date, slots, court, booking_players
            )
            print(
                f"Selected court {court.get('denominacion')} "
                f"(id {court.get('id')})."
            )
            print("Dry run; no reservation was sent. POST payload:")
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0

        rejected: list[str] = []
        for attempt, court in enumerate(candidates, start=1):
            payload = make_booking_payload(
                args.date, slots, court, booking_players
            )
            court_description = (
                f"court {court.get('denominacion')} (id {court.get('id')})"
            )
            print(
                f"Booking attempt {attempt}/{len(candidates)}: {court_description}..."
            )
            # Transport failures are deliberately allowed to escape. A timeout does
            # not prove that the server failed to create the reservation, so trying
            # another court could result in two bookings.
            response = request_json(
                "POST",
                f"{BASE_URL}/api/v1/reservas",
                auth_header,
                payload=payload,
                timeout=args.timeout,
            )
            print("Booking response:")
            print(json.dumps(response, ensure_ascii=False, indent=2))
            if response.get("status") == "success":
                print(f"Booking confirmed on {court_description}.")
                return 0

            rejected.append(court_description)
            if attempt < len(candidates):
                print(
                    f"Booking rejected for {court_description}; trying the next "
                    "available court immediately...",
                    file=sys.stderr,
                )

        raise GebaError(
            "booking was rejected for "
            + ", ".join(rejected)
            + f"; last response: {response.get('message') or response}"
        )
    except (GebaError, KeyError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
