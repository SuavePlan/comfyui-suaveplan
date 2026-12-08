import json
import unittest

import load_pack  # noqa: F401
from suaveplan.prompt.prompt_node import SuaveplanPrompt


def run_prompt(inputs, names, prompt=""):
    return SuaveplanPrompt.execute(inputs=inputs, prompt=prompt, names=json.dumps(names)).args


class PromptTest(unittest.TestCase):
    def test_substitutes_the_variables(self):
        args = run_prompt({"value0": {"country": "Japan"}, "value1": "film"}, {"value0": "l", "value1": "style"},
                          prompt="from {{l.country}}, {{style}}")
        self.assertEqual(args, ("from Japan, film", {"l": {"country": "Japan"}, "style": "film"}))

    def test_an_empty_prompt_gives_an_empty_string(self):
        self.assertEqual(run_prompt({}, {})[0], "")

    def test_without_names_uses_slot_ids(self):
        args = SuaveplanPrompt.execute(inputs={"value0": "x"}, prompt="{{value0}}").args
        self.assertEqual(args[0], "x")

    def test_nested_through_a_chain(self):
        pipe1 = run_prompt({"value0": "deep"}, {"value0": "something"})[1]
        pipe2 = run_prompt({"value0": pipe1}, {"value0": "pipe1"})[1]
        pipe3 = run_prompt({"value0": pipe2}, {"value0": "pipe2"})[1]
        args = run_prompt({"value0": pipe3}, {"value0": "pipe3"}, prompt="{{pipe3.pipe2.pipe1.something}}")
        self.assertEqual(args[0], "deep")

    def test_has_no_prefix_suffix_or_separator(self):
        inputs = SuaveplanPrompt.INPUT_TYPES()
        names = [*inputs["required"], *inputs.get("optional", {})]
        for removed in ("prefix", "suffix", "separator"):
            self.assertNotIn(removed, names)
