import unittest

import load_pack  # noqa: F401
from suaveplan.prompt.templating import substitute

VARS = {"pipe3": {"pipe2": {"pipe1": {"something": "deep"}}}, "locale": {"country": "Japan"},
        "n": 3, "f": 1.5, "b": True, "items": [1], "none": None, "braces": "{{n}}"}


class SubstituteTest(unittest.TestCase):
    def test_nested(self):
        self.assertEqual(substitute("{{pipe3.pipe2.pipe1.something}}", VARS), "deep")

    def test_spaces_inside_braces(self):
        self.assertEqual(substitute("{{ locale . country }}", VARS), "Japan")

    def test_scalars(self):
        self.assertEqual(substitute("{{n}} {{f}} {{b}}", VARS), "3 1.5 True")

    def test_unresolved_stays_as_written(self):
        for text in ["{{missing}}", "{{locale}}", "{{locale.city}}", "{{n.x}}", "{{items}}",
                     "{{none}}", "{{Locale.country}}", "{{}}", "{{locale..country}}"]:
            self.assertEqual(substitute(text, VARS), text)

    def test_single_pass(self):
        self.assertEqual(substitute("{{braces}}", VARS), "{{n}}")

    def test_extra_braces_are_kept(self):
        self.assertEqual(substitute("{{{n}}}", VARS), "{3}")
