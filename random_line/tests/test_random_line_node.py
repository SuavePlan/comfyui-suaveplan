import unittest

import load_pack  # noqa: F401
from suaveplan.random_line.random_line_node import SuaveplanRandomLine


def pick(text, seed=0):
    return SuaveplanRandomLine.execute(text=text, seed=seed).args[0]


class RandomLineTest(unittest.TestCase):
    def test_the_seed_counts_through_the_lines_and_wraps(self):
        picks = [pick("one\ntwo\nthree", seed) for seed in range(7)]

        self.assertEqual(picks, ["one", "two", "three", "one", "two", "three", "one"])

    def test_a_negative_seed_counts_back_from_the_last_line(self):
        picks = [pick("one\ntwo\nthree", seed) for seed in (-1, -2, -3, -4)]

        self.assertEqual(picks, ["three", "two", "one", "three"])

    def test_empty_lines_and_lines_of_spaces_are_left_out(self):
        text = "\n  \n one\n\t \r\n\ntwo  \n   \n"

        # the other lines come out as they were typed
        self.assertEqual([pick(text, seed) for seed in range(3)], [" one", "two  ", " one"])

    def test_no_lines_gives_an_empty_string(self):
        for text in ("", "  \n\n \t"):
            self.assertEqual(pick(text, 5), "", repr(text))

    def test_the_largest_seed_picks_a_line(self):
        self.assertEqual(pick("a\nb", 0xffffffffffffffff), "b")

    def test_inputs_and_outputs(self):
        inputs = SuaveplanRandomLine.INPUT_TYPES()["required"]
        self.assertEqual(list(inputs), ["text", "seed"])
        self.assertTrue(inputs["text"][1]["multiline"])
        self.assertTrue(inputs["seed"][1]["control_after_generate"])
        # below zero so that "decrement" carries on past 0 and wraps
        self.assertLess(inputs["seed"][1]["min"], 0)
        self.assertEqual((SuaveplanRandomLine.RETURN_NAMES, SuaveplanRandomLine.RETURN_TYPES), (["line"], ["STRING"]))


if __name__ == "__main__":
    unittest.main()
