import re

import torch
from PIL import ImageColor

from comfy_api.latest import io

NUMBER = r"(\d*\.?\d+)(%?)"
# 255, 0, 0 however it is dressed: in rgb() or rgba(), in brackets, as percentages. A fourth number is an alpha.
THREE_NUMBERS = re.compile(rf"(?:rgba?)?\s*[(\[]?\s*{NUMBER}[\s,;]+{NUMBER}[\s,;]+{NUMBER}(?:[\s,;/]+\d*\.?\d+%?)?\s*[)\]]?")
HEX = re.compile(r"(#|0x)?([0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})")
EXAMPLES = "a name (red), hex (#ff0000), 255, 0, 0 or hsl(0, 100%, 50%)"


def parse_color(text):
    """The red, green and blue, each 0 to 255, of the colour written as text. An alpha is read past."""
    # a colour copied out of a stylesheet brings its ; along
    typed = re.sub(r"[\s;]+$", "", text.lower()).strip()
    if numbers := THREE_NUMBERS.fullmatch(typed):
        parts = [numbers.group(1, 2), numbers.group(3, 4), numbers.group(5, 6)]
        # 1.0, 0, 0 is out of 1, but 1, 0, 0 is out of 255
        fractions = any("." in number for number, _ in parts) and all(float(number) <= 1 for number, _ in parts)
        color = tuple(round(float(number) * (2.55 if percent else 255 if fractions else 1)) for number, percent in parts)
        if max(color) <= 255:
            return color
    # without a # or 0x, three digits such as 255 are not taken for hex
    if (found := HEX.fullmatch(typed)) and (found[1] or len(found[2]) >= 6 or not found[2].isdigit()):
        typed = "#" + found[2]
    name = re.sub(r"[ _-]", "", typed)
    try:
        return ImageColor.getrgb(name if name in ImageColor.colormap else typed)[:3]
    except ValueError as e:
        raise ValueError(f"{text!r} is not a colour. Type {EXAMPLES}.") from e


class SuaveplanMaskImageColor(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="SuaveplanMaskImageColor",
            display_name="SuavePlan Mask Image Color",
            category="suaveplan",
            description="Make the pixels of one colour transparent.",
            inputs=[
                io.Image.Input("image"),
                io.String.Input("color", default="#ffffff", tooltip=f"The colour to make transparent: {EXAMPLES}."),
                io.Int.Input("tolerance", default=10, min=0, max=255,
                             tooltip="How far red, green and blue may each be from the colour. 0 takes that exact colour only."),
            ],
            outputs=[io.Image.Output(display_name="image"), io.Mask.Output(display_name="mask")],
        )

    @classmethod
    def execute(cls, image: torch.Tensor, color: str, tolerance: int):
        target = torch.tensor(parse_color(color), device=image.device)
        matches = ((image[..., :3] * 255).round() - target).abs().amax(dim=-1) <= tolerance
        alpha = image[..., 3] if image.shape[-1] == 4 else torch.ones_like(image[..., 0])
        alpha = alpha.masked_fill(matches, 0)
        # the mask is 1 where the picture is transparent, as ComfyUI's Load Image has it
        return io.NodeOutput(torch.cat((image[..., :3], alpha.unsqueeze(-1)), dim=-1), 1 - alpha)
