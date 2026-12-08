import unittest

import load_pack  # noqa: F401
from suaveplan.concatenate.concatenate_node import SuaveplanConcatenate


def join(strings, separator=", "):
    return SuaveplanConcatenate.execute(inputs=strings, separator=separator).args[0]


class ConcatenateTest(unittest.TestCase):
    def test_joins_the_strings_with_the_separator(self):
        self.assertEqual(join({"string0": "a", "string1": "b", "string2": "c"}), "a, b, c")

    def test_the_separator_is_used_as_typed(self):
        self.assertEqual(join({"string0": "a", "string1": "b"}, separator=" \n"), "a \nb")
        self.assertEqual(join({"string0": "a", "string1": "b"}, separator=""), "ab")

    def test_empty_strings_leave_no_separator(self):
        self.assertEqual(join({"string0": "", "string1": "a", "string2": "", "string3": "b", "string4": ""}), "a, b")

    def test_strings_of_spaces_are_kept(self):
        self.assertEqual(join({"string0": "a", "string1": " ", "string2": "b"}), "a,  , b")

    def test_one_string_comes_out_as_it_is(self):
        self.assertEqual(join({"string0": "a"}), "a")

    def test_no_strings_gives_an_empty_string(self):
        self.assertEqual(join({}), "")

    def test_inputs_and_outputs(self):
        inputs = SuaveplanConcatenate.INPUT_TYPES()
        separator = inputs["required"]["separator"][1]
        self.assertEqual(separator["default"], ", ")
        self.assertFalse(separator.get("multiline"))
        # no string is needed, and each one is a socket
        grown = inputs["required"]["inputs"][1]["template"]
        self.assertEqual((grown["prefix"], grown["min"], grown["max"]), ("string", 0, 100))
        self.assertEqual(grown["input"]["required"]["string"][0], "STRING")
        self.assertTrue(grown["input"]["required"]["string"][1]["forceInput"])
        self.assertEqual(SuaveplanConcatenate.RETURN_TYPES, ["STRING"])
