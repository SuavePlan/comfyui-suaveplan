import unittest

import torch

import load_pack  # noqa: F401
from suaveplan.luminance_difference.luminance_difference_node import SuaveplanLuminanceDifference

BLACK = torch.zeros(1, 2, 2, 3)
WHITE = torch.ones(1, 2, 2, 3)


def difference(image1, image2, invert=False):
    return SuaveplanLuminanceDifference.execute(image1=image1, image2=image2, invert=invert).args[0]


class LuminanceDifferenceTest(unittest.TestCase):
    def test_a_picture_against_itself_is_black(self):
        image = torch.rand(1, 4, 5, 3)

        torch.testing.assert_close(difference(image, image), torch.zeros(1, 4, 5, 3))

    def test_black_against_white_is_white_whichever_way_round(self):
        torch.testing.assert_close(difference(BLACK, WHITE), WHITE)
        torch.testing.assert_close(difference(WHITE, BLACK), WHITE)

    def test_each_colour_counts_as_bright_as_it_looks(self):
        primaries = torch.tensor([[[[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]]]])

        out = difference(primaries, torch.zeros_like(primaries))

        # grey, so the same in red, green and blue
        torch.testing.assert_close(out, torch.tensor([0.2126, 0.7152, 0.0722]).reshape(1, 1, 3, 1).expand(1, 1, 3, 3))

    def test_colours_of_one_brightness_do_not_differ(self):
        red = torch.tensor([[[[1.0, 0, 0]]]])

        torch.testing.assert_close(difference(red, torch.full((1, 1, 1, 3), 0.2126)), torch.zeros(1, 1, 1, 3))

    def test_invert_makes_a_match_white(self):
        torch.testing.assert_close(difference(BLACK, BLACK, invert=True), WHITE)
        torch.testing.assert_close(difference(BLACK, WHITE, invert=True), BLACK)

    def test_the_second_picture_is_resized_to_the_first(self):
        out = difference(torch.ones(1, 4, 6, 3), torch.ones(1, 8, 8, 3))

        torch.testing.assert_close(out, torch.zeros(1, 4, 6, 3))

    def test_transparency_is_left_out(self):
        clear = torch.ones(1, 2, 2, 4)
        clear[..., 3] = 0

        torch.testing.assert_close(difference(clear, WHITE), BLACK)
        torch.testing.assert_close(difference(WHITE, clear), BLACK)

    def test_one_picture_against_each_of_a_batch(self):
        batch = torch.cat((BLACK, WHITE, BLACK))
        expected = torch.cat((BLACK, WHITE, BLACK))

        torch.testing.assert_close(difference(batch, BLACK), expected)
        torch.testing.assert_close(difference(BLACK, batch), expected)

    def test_the_shorter_batch_starts_again(self):
        out = difference(torch.cat((BLACK, WHITE, BLACK)), torch.cat((BLACK, BLACK)))

        torch.testing.assert_close(out, torch.cat((BLACK, WHITE, BLACK)))

    def test_inputs_and_outputs(self):
        inputs = SuaveplanLuminanceDifference.INPUT_TYPES()["required"]
        self.assertEqual(list(inputs), ["image1", "image2", "invert"])
        self.assertEqual((inputs["invert"][0], inputs["invert"][1]["default"]), ("BOOLEAN", False))
        self.assertEqual(SuaveplanLuminanceDifference.RETURN_TYPES, ["IMAGE"])


if __name__ == "__main__":
    unittest.main()
