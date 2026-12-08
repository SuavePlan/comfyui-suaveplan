import unittest

import load_pack  # noqa: F401
from suaveplan.country_locale.locale_node import SuaveplanLocale


class LocaleTest(unittest.TestCase):
    def test_outputs(self):
        out = SuaveplanLocale.execute(continent={"continent": "Europe", "country": "France"}, seed=0)
        self.assertEqual(out.args, ({"continent": "Europe", "country": "France", "nationality": "French"},
                                    "Europe", "France", "French"))


    def test_seed_can_be_decremented_below_zero(self):
        # ComfyUI's "decrement" clamps at the minimum, so a minimum of 0 would stick on the first country
        seed = next(i for i in SuaveplanLocale.define_schema().inputs if i.id == "seed")
        self.assertLess(seed.min, 0)
