import re
import unittest
from pathlib import Path

import torch

import load_pack  # noqa: F401
from suaveplan.aspect_ratio import aspect_node
from suaveplan.aspect_ratio.aspect_node import SuaveplanAspectRatio


def run(x=1, y=1, megapixels=1.0, multiple=8):
    return SuaveplanAspectRatio.execute(x=x, y=y, megapixels=megapixels, multiple=multiple).args


# with a picture of this size connected, and other numbers typed
def run_picture(wide, tall):
    return SuaveplanAspectRatio.execute(x=5, y=7, megapixels=1.0, multiple=8, image=torch.zeros(1, tall, wide, 3))


class AspectRatioTest(unittest.TestCase):
    def test_a_square_megapixel_by_default(self):
        pipe, width, height, megapixels, latent = run()

        self.assertEqual((width, height, megapixels), (1024, 1024, 1.0))
        self.assertEqual(pipe, {"aspect_ratio": "1:1", "x": 1, "y": 1, "multiple": 8, "width": 1024, "height": 1024,
                                "megapixels": 1.0})
        # the same as ComfyUI's Empty Latent Image, so that samplers adapt it to their model
        self.assertEqual((tuple(latent["samples"].shape), latent["downscale_ratio_spacial"]), ((1, 4, 128, 128), 8))
        self.assertFalse(latent["samples"].any())

    def test_width_and_height_follow_the_ratio_and_the_size(self):
        for arguments, size, megapixels in (((16, 9), (1368, 768), 1.002),
                                            ((9, 16), (768, 1368), 1.002),
                                            ((16, 9, 1.0, 64), (1344, 768), 0.984),
                                            ((3, 2, 2.0), (1776, 1184), 2.005)):
            pipe, width, height, shown, latent = run(*arguments)

            self.assertEqual(((width, height), shown), (size, megapixels), arguments)
            self.assertEqual((pipe["width"], pipe["height"], pipe["megapixels"]), (*size, megapixels))
            self.assertEqual(tuple(latent["samples"].shape[2:]), (height // 8, width // 8))

    def test_neither_side_is_less_than_the_multiple(self):
        _, width, height, _, latent = run(10000, 1, 0.1, 128)

        self.assertEqual((height, width % 128), (128, 0))
        self.assertEqual(latent["samples"].shape[2], 16)

    def test_a_picture_picks_the_ratio_instead_of_x_and_y(self):
        output = run_picture(3000, 2000)

        # pipe, width, height and megapixels, just as if 3 and 2 had been typed
        self.assertEqual(output.args[:4], run(3, 2)[:4])
        self.assertEqual(output.args[4]["samples"].shape, run(3, 2)[4]["samples"].shape)
        self.assertEqual(output.ui, {"aspect_ratio": ["3:2"]})

    def test_the_nearest_ratio_to_a_picture(self):
        for size, ratio in (((1024, 1024), "1:1"), ((1920, 1080), "16:9"), ((1080, 1920), "9:16"),
                            ((2560, 1080), "21:9"), ((1920, 1200), "3:2"), ((4000, 500), "21:9"),
                            # about halfway between two: turning the picture turns the ratio
                            ((1000, 613), "3:2"), ((613, 1000), "2:3")):
            self.assertEqual(run_picture(*size).args[0]["aspect_ratio"], ratio, size)

    def test_nothing_to_fill_in_without_a_picture(self):
        self.assertIsNone(SuaveplanAspectRatio.execute(x=3, y=2, megapixels=1.0, multiple=8).ui)

    def test_the_page_lists_the_same_ratios(self):
        page = (Path(__file__).parents[2] / "web" / "aspect.js").read_text(encoding="utf-8")

        listed = re.search(r"const RATIOS = \[(.*)\]", page)[1]
        self.assertEqual(re.findall(r"'(.*?)'", listed), aspect_node.RATIOS)

    def test_inputs_and_outputs(self):
        inputs = SuaveplanAspectRatio.INPUT_TYPES()["required"]
        self.assertEqual(list(inputs), ["x", "y", "megapixels", "multiple"])
        self.assertEqual([inputs[name][1]["default"] for name in inputs], [1, 1, 1.0, 8])
        self.assertEqual(list(SuaveplanAspectRatio.INPUT_TYPES()["optional"]), ["image"])
        self.assertEqual(SuaveplanAspectRatio.INPUT_TYPES()["optional"]["image"][0], "IMAGE")
        multiple = inputs["multiple"][1]
        self.assertEqual((multiple["min"], multiple["max"], multiple["step"]), (8, 128, 8))
        self.assertEqual(SuaveplanAspectRatio.RETURN_NAMES, ["pipe", "width", "height", "megapixels", "latent_image"])
        self.assertEqual(SuaveplanAspectRatio.RETURN_TYPES, ["SUAVEPLAN_PIPE", "INT", "INT", "FLOAT", "LATENT"])


if __name__ == "__main__":
    unittest.main()
