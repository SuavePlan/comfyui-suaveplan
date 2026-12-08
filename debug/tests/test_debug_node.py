import json
import unittest

import load_pack  # noqa: F401
from suaveplan.debug.debug_node import SuaveplanDebug


class DebugTest(unittest.TestCase):
    def show(self, inputs, names):
        return SuaveplanDebug.execute(inputs=inputs, names=json.dumps(names)).ui.as_dict()["text"][0]

    def test_lists_every_dot_path_with_its_value(self):
        inputs = {"value0": {"continent": "Europe", "country": "France"}, "value1": {"pipe1": {"something": "deep"}},
                  "value2": 0.5, "value3": object(), "value4": {"samples": [1]}, "value5": {}}
        names = {"value0": "l", "value1": "pipe2", "value2": "strength", "value3": "model", "value4": "latent",
                 "value5": "empty"}
        self.assertEqual(self.show(inputs, names).splitlines(), [
            "l.continent = Europe",
            "l.country = France",
            "pipe2.pipe1.something = deep",
            "strength = 0.5",
            "model = (not usable as text)",
            "latent.samples = (not usable as text)",
            "empty = (not usable as text)",
        ])

    def test_nothing_connected(self):
        self.assertEqual(self.show({}, {}), "")
