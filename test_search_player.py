import unittest

from search_player import parse_name, player_search_url


class PlayerSearchTests(unittest.TestCase):
    def test_name_assignment_is_parsed(self):
        self.assertEqual(parse_name("name=mariano barbieri"), "mariano barbieri")

    def test_plain_name_is_parsed(self):
        self.assertEqual(parse_name("Mariano Barbieri"), "Mariano Barbieri")

    def test_empty_name_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_name("name=")

    def test_search_url_encodes_spaces_as_percent_20(self):
        self.assertEqual(
            player_search_url("mariano barbieri"),
            "https://geba.appfive.com.ar/api/v1/usuarios/reservas/"
            "?qpage=0&buscar=mariano%20barbieri",
        )

    def test_search_url_supports_another_page(self):
        self.assertIn("qpage=2", player_search_url("mariano barbieri", page=2))


if __name__ == "__main__":
    unittest.main()
