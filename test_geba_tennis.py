import unittest
from unittest.mock import patch

from geba_tennis import (
    GebaError,
    booking_candidates,
    generate_slots,
    main,
    make_booking_payload,
    normalize_cli_args,
    parse_player_names,
    parse_real_players,
    parse_slots,
    resolve_players,
    select_court,
)


class SlotTests(unittest.TestCase):
    def test_default_style_start_generates_ninety_minutes(self):
        self.assertEqual(generate_slots("1500"), ["1500", "1530", "1600"])

    def test_early_start(self):
        self.assertEqual(generate_slots("0830"), ["0830", "0900", "0930"])

    def test_explicit_slots(self):
        self.assertEqual(
            parse_slots("0830,0900,0930"), ["0830", "0900", "0930"]
        )

    def test_rejects_non_consecutive_slots(self):
        with self.assertRaises(ValueError):
            parse_slots("0830,0930,1000")

    def test_rejects_crossing_midnight(self):
        with self.assertRaises(ValueError):
            generate_slots("2300")


class BookingTests(unittest.TestCase):
    def setUp(self):
        self.courts = [
            {"id": "243", "denominacion": "1", "reservada": 0},
            {"id": "248", "denominacion": "6", "reservada": 0},
        ]

    def test_selects_first_available_by_default(self):
        self.assertEqual(select_court(self.courts, None)["id"], "243")

    def test_selects_by_display_number(self):
        self.assertEqual(select_court(self.courts, "6")["id"], "248")

    def test_payload_uses_internal_court_id(self):
        payload = make_booking_payload(
            "2026-09-12", ["1500", "1530", "1600"], self.courts[1]
        )
        self.assertEqual(payload["cancha"], "248")
        self.assertEqual(payload["hora"], ["1500", "1530", "1600"])
        self.assertIn("Cancha: 6", payload["mensaje"])

    def test_retry_uses_at_most_three_available_courts(self):
        courts = [
            *self.courts,
            {"id": "251", "denominacion": "9", "reservada": 0},
            {"id": "254", "denominacion": "12", "reservada": 0},
        ]
        candidates = booking_candidates(courts, None, retry=True)
        self.assertEqual(
            [court["denominacion"] for court in candidates], ["1", "6", "9"]
        )

    def test_retry_starts_with_requested_court(self):
        candidates = booking_candidates(self.courts, 6, retry=True)
        self.assertEqual(
            [court["denominacion"] for court in candidates], ["6"]
        )

    def test_minimum_court_starts_with_next_available_number(self):
        candidates = booking_candidates(self.courts, 3, retry=True)
        self.assertEqual(
            [court["denominacion"] for court in candidates], ["6"]
        )

    def test_minimum_court_never_returns_lower_courts(self):
        courts = [
            {"id": "251", "denominacion": "9", "reservada": 0},
            *self.courts,
            {"id": "254", "denominacion": "12", "reservada": 0},
        ]
        candidates = booking_candidates(courts, 3, retry=True)
        self.assertEqual(
            [court["denominacion"] for court in candidates], ["6", "9", "12"]
        )

    def test_accepts_cancha_equals_parameter(self):
        self.assertEqual(
            normalize_cli_args(["--date", "2026-09-12", "cancha=3"]),
            ["--date", "2026-09-12", "--cancha=3"],
        )

    def test_accepts_players_equals_parameter(self):
        argument = "players=Ana Pérez,Juan Carlos Gómez,María López"
        self.assertEqual(
            normalize_cli_args([argument]),
            ["--players=Ana Pérez,Juan Carlos Gómez,María López"],
        )

    def test_accepts_player_reales_equals_parameter(self):
        argument = (
            "player_reales=5786:Mariano Barbieri,"
            "8614:Joaquín Ordoñez,1313:Daniel Sher"
        )
        self.assertEqual(
            normalize_cli_args([argument]),
            [
                "--player-reales=5786:Mariano Barbieri,"
                "8614:Joaquín Ordoñez,1313:Daniel Sher"
            ],
        )

    @patch("geba_tennis.get_available_courts")
    @patch("geba_tennis.request_json")
    def test_cancha_number_is_converted_to_internal_id(
        self, request_mock, courts_mock
    ):
        courts_mock.return_value = [
            self.courts[0],
            {"id": "245", "denominacion": "3", "reservada": 0},
            self.courts[1],
        ]
        request_mock.return_value = {"status": "success", "message": "ok"}

        result = main(["--date", "2026-09-12", "cancha=3"])

        self.assertEqual(result, 0)
        self.assertEqual(request_mock.call_args.kwargs["payload"]["cancha"], "245")

    @patch("geba_tennis.resolve_players")
    @patch("geba_tennis.get_available_courts")
    @patch("geba_tennis.request_json")
    def test_dynamic_players_are_used_in_booking_payload(
        self, request_mock, courts_mock, resolve_mock
    ):
        courts_mock.return_value = self.courts
        resolved = [
            {"id": "10", "nombre": "Ana Pérez", "avatar": None, "avatar_min": None},
            {"id": "11", "nombre": "Juan Carlos Gómez", "avatar": None, "avatar_min": None},
            {"id": "12", "nombre": "María López", "avatar": None, "avatar_min": None},
        ]
        resolve_mock.return_value = resolved
        request_mock.return_value = {"status": "success", "message": "ok"}

        result = main(
            [
                "--date",
                "2026-09-12",
                "players=Ana Pérez, Juan Carlos Gómez, María López",
            ]
        )

        self.assertEqual(result, 0)
        resolve_mock.assert_called_once()
        self.assertEqual(request_mock.call_args.kwargs["payload"]["jugadores"], resolved)

    @patch("geba_tennis.resolve_players")
    @patch("geba_tennis.get_available_courts")
    @patch("geba_tennis.request_json")
    def test_real_players_bypass_search_and_have_null_avatars(
        self, request_mock, courts_mock, resolve_mock
    ):
        courts_mock.return_value = self.courts
        request_mock.return_value = {"status": "success", "message": "ok"}

        result = main(
            [
                "--date",
                "2026-09-12",
                "player_reales=5786:Mariano Barbieri,"
                "8614:Joaquín Ordoñez,1313:Daniel Sher",
            ]
        )

        self.assertEqual(result, 0)
        resolve_mock.assert_not_called()
        posted_players = request_mock.call_args.kwargs["payload"]["jugadores"]
        self.assertEqual([player["id"] for player in posted_players], ["5786", "8614", "1313"])
        self.assertTrue(
            all(
                player["avatar"] is None and player["avatar_min"] is None
                for player in posted_players
            )
        )

    def test_retry_is_disabled_by_default(self):
        candidates = booking_candidates(self.courts, None, retry=False)
        self.assertEqual([court["denominacion"] for court in candidates], ["1"])

    @patch("geba_tennis.get_available_courts")
    @patch("geba_tennis.request_json")
    def test_retry_posts_until_a_booking_succeeds(self, request_mock, courts_mock):
        courts_mock.return_value = [
            *self.courts,
            {"id": "251", "denominacion": "9", "reservada": 0},
        ]
        request_mock.side_effect = [
            {"status": "error", "message": "court unavailable"},
            {"status": "error", "message": "court unavailable"},
            {"status": "success", "message": "ok"},
        ]

        result = main(["--date", "2026-09-12", "--retry"])

        self.assertEqual(result, 0)
        self.assertEqual(request_mock.call_count, 3)
        posted_courts = [
            call.kwargs["payload"]["cancha"] for call in request_mock.call_args_list
        ]
        self.assertEqual(posted_courts, ["243", "248", "251"])

    @patch("geba_tennis.get_available_courts")
    @patch("geba_tennis.request_json")
    def test_without_retry_only_posts_once(self, request_mock, courts_mock):
        courts_mock.return_value = self.courts
        request_mock.return_value = {
            "status": "error",
            "message": "court unavailable",
        }

        result = main(["--date", "2026-09-12"])

        self.assertEqual(result, 1)
        self.assertEqual(request_mock.call_count, 1)


class PlayerResolutionTests(unittest.TestCase):
    def test_parses_three_real_players(self):
        players = parse_real_players(
            "5786:Mariano Barbieri,8614:Joaquín Ordoñez,1313:Daniel Sher"
        )
        self.assertEqual(players[0]["id"], "5786")
        self.assertEqual(players[0]["nombre"], "Mariano Barbieri")
        self.assertIsNone(players[0]["avatar"])
        self.assertIsNone(players[0]["avatar_min"])

    def test_real_players_require_exactly_three_entries(self):
        with self.assertRaises(ValueError):
            parse_real_players("5786:Mariano Barbieri,8614:Joaquín Ordoñez")

    def test_real_players_require_numeric_unique_ids(self):
        with self.assertRaises(ValueError):
            parse_real_players(
                "abc:Mariano Barbieri,8614:Joaquín Ordoñez,1313:Daniel Sher"
            )
        with self.assertRaises(ValueError):
            parse_real_players(
                "5786:Mariano Barbieri,5786:Joaquín Ordoñez,1313:Daniel Sher"
            )

    def test_parses_three_names_with_multiple_first_names(self):
        self.assertEqual(
            parse_player_names(
                "Ana Pérez, Juan Gómez, María Laura de los Ángeles López"
            ),
            ["Ana Pérez", "Juan Gómez", "María Laura de los Ángeles López"],
        )

    def test_requires_exactly_three_names(self):
        with self.assertRaises(ValueError):
            parse_player_names("Ana Pérez, Juan Gómez")

    def test_requires_first_name_and_surname(self):
        with self.assertRaises(ValueError):
            parse_player_names("Ana Pérez, Madonna, Juan Gómez")

    @patch("geba_tennis.search_players")
    def test_each_player_must_have_exactly_one_result(self, search_mock):
        search_mock.side_effect = [
            [{"id": "10", "nombre": "Ana Pérez"}],
            [],
        ]
        with self.assertRaisesRegex(GebaError, "returned 0 results"):
            resolve_players(
                ["Ana Pérez", "Juan Gómez", "María López"],
                "auth",
                15,
            )

    @patch("geba_tennis.search_players")
    def test_multiple_results_are_rejected(self, search_mock):
        search_mock.return_value = [
            {"id": "10", "nombre": "Ana Pérez"},
            {"id": "11", "nombre": "Ana María Pérez"},
        ]
        with self.assertRaisesRegex(GebaError, "returned 2 results"):
            resolve_players(
                ["Ana Pérez", "Juan Gómez", "María López"],
                "auth",
                15,
            )


if __name__ == "__main__":
    unittest.main()
