import unittest

import torch

import load_pack  # noqa: F401
from suaveplan.mask_color.mask_color_node import SuaveplanMaskImageColor, parse_color

RED = (255, 0, 0)


def picture(*pixels):
    """A batch of one picture, one pixel high, of colours given as 0 to 255."""
    return torch.tensor([[pixels]], dtype=torch.float32) / 255


def mask_color(image, color="red", tolerance=0):
    return SuaveplanMaskImageColor.execute(image=image, color=color, tolerance=tolerance).args


class ParseColorTest(unittest.TestCase):
    def test_names(self):
        for typed, expected in (("red", RED), (" Red ", RED), ("cornflower blue", (100, 149, 237)),
                                ("Dark-Slate_Gray", (47, 79, 79)), ("lime", (0, 255, 0))):
            self.assertEqual(parse_color(typed), expected, typed)

    def test_hex(self):
        for typed in ("#ff0000", "#FF0000", "ff0000", "0xFF0000", "#f00", "f00", "#ff000080", "ff0000ff", "#f008"):
            self.assertEqual(parse_color(typed), RED, typed)

    def test_three_numbers(self):
        for typed in ("255,0,0", "255, 0, 0", "255 0 0", "255;0;0", "(255, 0, 0)", "[255, 0, 0]", "rgb(255, 0, 0)",
                      "RGB(255,0,0)", "rgba(255, 0, 0, 0.5)", "rgb(255 0 0 / 50%)", "255, 0, 0, 128"):
            self.assertEqual(parse_color(typed), RED, typed)

    def test_any_amount_of_space_or_none(self):
        for typed in ("255,0,0", "255,     0,0", "255 ,0 , 0", "  255  ,  0  ,  0  ", "255,\t0,\n0", "rgb ( 255 , 0 , 0 )",
                      "hsl( 0 ,100%,     50% )"):
            self.assertEqual(parse_color(typed), RED, typed)
        self.assertEqual(parse_color("cornflower     blue"), (100, 149, 237))

    def test_semicolons_at_the_end_are_dropped(self):
        for typed in ("#ff0000;", "ff0000;", "255, 0, 0;", "rgb(255, 0, 0);", "hsl(0, 100%, 50%);", "red;", "red ; ; "):
            self.assertEqual(parse_color(typed), RED, typed)

    def test_percentages_and_fractions(self):
        for typed in ("100%, 0%, 0%", "rgb(100%, 0%, 0%)", "1.0, 0, 0", "(1.0, 0.0, 0.0)"):
            self.assertEqual(parse_color(typed), RED, typed)
        self.assertEqual(parse_color("0.2, 0.4, .6"), (51, 102, 153))
        # whole numbers are out of 255, however small
        self.assertEqual(parse_color("1, 0, 0"), (1, 0, 0))
        self.assertEqual(parse_color("255.0, 0.0, 0.0"), RED)

    def test_hsl_and_hsv(self):
        for typed in ("hsl(0, 100%, 50%)", "hsv(0, 100%, 100%)", "HSB(0, 100%, 100%)"):
            self.assertEqual(parse_color(typed), RED, typed)

    def test_what_is_not_a_colour_says_what_would_be(self):
        for typed in ("", "nope", "255", "255, 0", "300, 0, 0", "#12", "#ggg"):
            with self.assertRaises(ValueError, msg=typed) as raised:
                parse_color(typed)
            self.assertIn("#ff0000", str(raised.exception))


class MaskImageColorTest(unittest.TestCase):
    def test_the_colour_becomes_transparent_and_the_rest_stays(self):
        image = picture((255, 0, 0), (0, 255, 0), (254, 0, 0))

        out, mask = mask_color(image)

        self.assertEqual(out.shape, (1, 1, 3, 4))
        torch.testing.assert_close(out[..., :3], image)
        self.assertEqual(out[..., 3].tolist(), [[[0.0, 1.0, 1.0]]])
        # as ComfyUI's Load Image has it: 1 where the picture is transparent
        self.assertEqual(mask.tolist(), [[[1.0, 0.0, 0.0]]])

    def test_tolerance_is_how_far_each_of_red_green_and_blue_may_be(self):
        image = picture((245, 10, 10), (244, 0, 0), (255, 11, 0), (255, 0, 0))

        _, mask = mask_color(image, tolerance=10)

        self.assertEqual(mask.tolist(), [[[1.0, 0.0, 0.0, 1.0]]])

    def test_the_largest_tolerance_takes_everything(self):
        _, mask = mask_color(picture((0, 255, 255), (12, 34, 56)), tolerance=255)

        self.assertEqual(mask.tolist(), [[[1.0, 1.0]]])

    def test_what_was_already_transparent_stays_so(self):
        image = torch.tensor([[[[1.0, 0.0, 0.0, 1.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.5]]]])

        out, mask = mask_color(image)

        self.assertEqual(out[..., 3].tolist(), [[[0.0, 0.0, 0.5]]])
        self.assertEqual(mask.tolist(), [[[1.0, 1.0, 0.5]]])
        self.assertEqual(image[..., 3].tolist(), [[[1.0, 0.0, 0.5]]])

    def test_every_picture_of_a_batch(self):
        image = torch.cat((picture((255, 0, 0), (0, 0, 0)), picture((0, 0, 0), (255, 0, 0))))

        out, mask = mask_color(image, color="#ff0000")

        self.assertEqual(out.shape, (2, 1, 2, 4))
        self.assertEqual(mask.tolist(), [[[1.0, 0.0]], [[0.0, 1.0]]])

    def test_inputs_and_outputs(self):
        inputs = SuaveplanMaskImageColor.INPUT_TYPES()["required"]
        self.assertEqual(list(inputs), ["image", "color", "tolerance"])
        self.assertEqual(inputs["color"][0], "STRING")
        self.assertEqual(parse_color(inputs["color"][1]["default"]), (255, 255, 255))
        tolerance = inputs["tolerance"][1]
        self.assertEqual((tolerance["default"], tolerance["min"], tolerance["max"]), (10, 0, 255))
        self.assertEqual(SuaveplanMaskImageColor.RETURN_TYPES, ["IMAGE", "MASK"])


if __name__ == "__main__":
    unittest.main()
