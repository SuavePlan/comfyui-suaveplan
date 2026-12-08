import unittest
from datetime import datetime

from temp_keys import TempKeysTest
from suaveplan.sealed_images.filenames import next_number, remember_number, resolve_prefix

NOW = datetime(2026, 12, 5, 9, 7, 3)


def resolve(prefix, **variables):
    return resolve_prefix(prefix, variables, NOW)


class FilenamesTest(unittest.TestCase):
    def test_default_prefix(self):
        self.assertEqual(resolve("{{YYYY-MM-dd}}/ComfyUI_"), "2026-12-05/ComfyUI")

    def test_time_codes(self):
        self.assertEqual(resolve("{{HHmmss}} {{ HH-mm }}"), "090703 09-07")

    def test_typed_separators_in_a_date(self):
        self.assertEqual(resolve("{{YYYY/MM}}/{{HH:mm}}"), "2026/12/09_07")

    def test_connected_values(self):
        self.assertEqual(resolve("{{l.country}}/{{style}}", l={"country": "Japan"}, style="film"), "Japan/film")

    def test_a_connected_name_beats_a_date_code(self):
        self.assertEqual(resolve("{{dd}}", dd="mine"), "mine")

    def test_anything_else_stays_as_written(self):
        self.assertEqual(resolve("{{l.nope}} {{Y}} {{model}} {{--}}", model=object()),
                         "{{l.nope}} {{Y}} {{model}} {{--}}")

    def test_only_typed_slashes_make_folders(self):
        self.assertEqual(resolve("{{x}}/y", x="a/b\\c"), "a_b_c/y")

    def test_characters_windows_forbids(self):
        self.assertEqual(resolve("{{x}}", x='a: "b"?\nc'), "a_ _b___c")

    def test_trailing_underscores_leave_room_for_the_counter(self):
        self.assertEqual((resolve("a__"), resolve("folder/_")), ("a", "folder/_"))

    def test_an_empty_value_does_not_leave_a_rooted_path(self):
        self.assertEqual(resolve("{{x}}/name", x=""), "name")

    def test_long_parts_are_cut(self):
        self.assertEqual(resolve("{{x}}/y", x="a" * 300), "a" * 150 + "/y")


class NumbersTest(TempKeysTest):
    def test_numbering_goes_on_after_the_last_remembered_picture(self):
        self.assertEqual(next_number("out", "shot", 1), 1)

        remember_number("out", "shot", 5)

        self.assertEqual(next_number("out", "shot", 1), 6)
        # the pictures that can be seen may be further on
        self.assertEqual(next_number("out", "shot", 9), 9)

    def test_each_folder_and_prefix_counts_alone(self):
        remember_number("out", "shot", 5)
        remember_number("out", "other", 2)
        remember_number("elsewhere", "shot", 8)

        self.assertEqual([next_number("out", "shot", 1), next_number("out", "other", 1), next_number("elsewhere", "shot", 1),
                          next_number("out", "new", 1)], [6, 3, 9, 1])

    def test_the_last_number_replaces_the_one_before(self):
        remember_number("out", "shot", 5)
        remember_number("out", "shot", 6)

        self.assertEqual(next_number("out", "shot", 1), 7)

    def test_the_prefix_is_not_kept(self):
        remember_number("a folder", "secret prefix", 5)

        text = (self.keys / "numbers.json").read_text()

        self.assertNotIn("secret", text)
        self.assertNotIn("folder", text)


if __name__ == "__main__":
    unittest.main()
