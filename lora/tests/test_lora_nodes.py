import json
import unittest
from unittest import mock

import load_pack  # noqa: F401
import nodes
from suaveplan.lora.lora_nodes import SuaveplanLoraApply, SuaveplanLoraStack


def stack(rows, upstream=None):
    loras = json.dumps([{"lora": lora, "strength": strength} for lora, strength in rows])
    return SuaveplanLoraStack.execute(loras=loras, lora_stack=upstream).args[0]


def run_apply(stacks, seed=0, enabled=True, model="base"):
    inputs = {f"lora_stack{i}": entries for i, entries in enumerate(stacks)}
    return SuaveplanLoraApply.execute(model=model, lora_stack_enabled=enabled, seed=seed, stacks=inputs).args


def apply(stacks, seed=0, enabled=True, model="base"):
    return run_apply(stacks, seed, enabled, model)[0]


def fake_loader(model, lora_name, strength_model):
    return (f"{model}+{lora_name}@{strength_model}",)


class LoraStackTest(unittest.TestCase):
    def test_gives_the_rows_in_order(self):
        self.assertEqual(stack([("a.safetensors", 0.5), ("sub\\b.safetensors", -2)]),
                         [("a.safetensors", 0.5), ("sub\\b.safetensors", -2)])

    def test_no_rows_gives_an_empty_stack(self):
        self.assertEqual(stack([]), [])

    def test_follows_the_stack_it_is_chained_to(self):
        upstream = stack([("a.safetensors", 1.0)])

        self.assertEqual(stack([("b.safetensors", 0.5)], upstream), [("a.safetensors", 1.0), ("b.safetensors", 0.5)])
        # the stack it was chained to is left as it was
        self.assertEqual(upstream, [("a.safetensors", 1.0)])

    def test_inputs_and_outputs(self):
        inputs = SuaveplanLoraStack.INPUT_TYPES()
        self.assertEqual(list(inputs["required"]), ["loras"])
        self.assertEqual(list(inputs["optional"]), ["lora_stack"])
        self.assertEqual(inputs["optional"]["lora_stack"][0], "SUAVEPLAN_LORA_STACK")
        self.assertEqual((SuaveplanLoraStack.RETURN_NAMES, SuaveplanLoraStack.RETURN_TYPES),
                         (["lora_stack"], ["SUAVEPLAN_LORA_STACK"]))


class LoraApplyTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(nodes.LoraLoaderModelOnly, "load_lora_model_only",
                                    lambda self, *args: fake_loader(*args))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_applies_every_entry_of_the_stack_in_order(self):
        self.assertEqual(apply([[("a", 1.0), ("b", -0.5)]]), "base+a@1.0+b@-0.5")

    def test_one_connected_stack_is_always_applied(self):
        self.assertEqual({apply([[("a", 1.0)]], seed) for seed in (-3, 0, 1, 7)}, {"base+a@1.0"})

    def test_the_seed_picks_a_stack_counting_from_the_top_socket(self):
        stacks = [[("a", 1.0)], [("b", 1.0)], [("c", 1.0)]]

        self.assertEqual([apply(stacks, seed) for seed in range(4)],
                         ["base+a@1.0", "base+b@1.0", "base+c@1.0", "base+a@1.0"])
        # decrement carries on below 0
        self.assertEqual([apply(stacks, seed) for seed in (-1, -2)], ["base+c@1.0", "base+b@1.0"])

    def test_an_empty_stack_applies_nothing(self):
        self.assertEqual(apply([[("a", 1.0)], []], seed=1), "base")

    def test_nothing_connected_passes_the_model_through(self):
        self.assertEqual(apply([]), "base")

    def test_disabled_passes_the_model_through(self):
        self.assertEqual(apply([[("a", 1.0)]], enabled=False), "base")

    def test_enabled_output_says_a_stack_was_applied(self):
        self.assertTrue(run_apply([[("a", 1.0)], [("b", 1.0)]], seed=1)[1])

    def test_enabled_output_is_off_when_switched_off(self):
        self.assertFalse(run_apply([[("a", 1.0)]], enabled=False)[1])

    def test_enabled_output_is_off_with_nothing_connected(self):
        self.assertFalse(run_apply([])[1])

    def test_inputs_and_outputs(self):
        inputs = SuaveplanLoraApply.INPUT_TYPES()["required"]
        self.assertEqual(list(inputs), ["model", "lora_stack_enabled", "seed", "stacks"])
        self.assertTrue(inputs["lora_stack_enabled"][1]["default"])
        self.assertTrue(inputs["seed"][1]["control_after_generate"])
        # below zero so that "decrement" carries on past 0 and wraps
        self.assertLess(inputs["seed"][1]["min"], 0)
        self.assertEqual((SuaveplanLoraApply.RETURN_NAMES, SuaveplanLoraApply.RETURN_TYPES),
                         (["model", "enabled"], ["MODEL", "BOOLEAN"]))


class LoraNameTest(unittest.TestCase):
    # the real loader, which is where a name is checked against the loras folder
    def test_a_name_outside_the_loras_folder_is_refused(self):
        with self.assertRaises(FileNotFoundError):
            apply([[("..\\..\\main.py", 1.0)]], model=object())

    def test_a_strength_of_zero_is_skipped(self):
        model = object()

        self.assertIs(apply([[("missing.safetensors", 0)]], model=model), model)


if __name__ == "__main__":
    unittest.main()
