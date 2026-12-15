import unittest

import load_pack  # noqa: F401
from suaveplan.country_locale.countries import CONTINENTS, pick_country


class CountriesTest(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(list(CONTINENTS), ["Africa", "Antarctica", "Asia", "Europe", "North America", "Oceania", "South America"])
        self.assertEqual({name: len(c) for name, c in CONTINENTS.items()},
                         {"Africa": 60, "Antarctica": 1, "Asia": 51, "Europe": 56,
                          "North America": 41, "Oceania": 29, "South America": 16})
        self.assertEqual(len({name for c in CONTINENTS.values() for name in c}), 254)

    def test_each_continent_is_alphabetical(self):
        for countries in CONTINENTS.values():
            self.assertEqual(list(countries), sorted(countries))

    def test_spot_checks(self):
        for continent, country, nationality in [
                ("Europe", "Russia", "Russian"), ("Asia", "Turkey", "Turkish"), ("Africa", "Egypt", "Egyptian"),
                ("Europe", "Netherlands", "Dutch"), ("Asia", "Taiwan", "Taiwanese"), ("Europe", "Kosovo", "Kosovar"),
                ("Asia", "Palestine", "Palestinian"), ("Europe", "Vatican City", "Vatican"),
                ("Europe", "England", "English"), ("Europe", "Scotland", "Scottish"),
                ("Europe", "Wales", "Welsh"), ("Europe", "Northern Ireland", "Northern Irish"),
                ("North America", "Greenland", "Greenlandic"), ("North America", "Puerto Rico", "Puerto Rican"),
                ("Asia", "Hong Kong", "Hongkonger"), ("Oceania", "Cook Islands", "Cook Islander"),
                ("Oceania", "Niue", "Niuean"), ("Antarctica", "Antarctica", "")]:
            self.assertEqual(CONTINENTS[continent][country], nationality)

    def test_all_counts_through_the_continent_and_wraps(self):
        countries = sorted(CONTINENTS["Oceania"])
        picks = [pick_country("Oceania", "all", seed)[1] for seed in range(len(countries) * 2)]
        self.assertEqual(picks, countries * 2)

    def test_decrementing_past_zero_wraps_to_the_last_country(self):
        self.assertEqual(pick_country("Oceania", "all", -1)[1], sorted(CONTINENTS["Oceania"])[-1])

    def test_all_reports_the_real_continent(self):
        for seed in range(50):
            continent, country, nationality = pick_country("all", "all", seed)
            self.assertEqual(CONTINENTS[continent][country], nationality)

    def test_chosen_country_ignores_seed(self):
        self.assertEqual(pick_country("Europe", "France", 1), ("Europe", "France", "French"))
        self.assertEqual(pick_country("Europe", "France", 999), ("Europe", "France", "French"))
        self.assertEqual(pick_country("all", "Japan", 0), ("Asia", "Japan", "Japanese"))
