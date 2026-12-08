import math

from comfy_api.latest import io

import nodes

from ..prompt.prompt_node import SuaveplanPipe

# the standard ratios, which web/aspect.js lists too
RATIOS = ["1:1", "3:2", "2:3", "4:3", "3:4", "5:4", "4:5", "16:9", "9:16", "21:9", "9:21"]


class SuaveplanAspectRatio(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="SuaveplanAspectRatio",
            display_name="SuavePlan Any Aspect Ratio",
            category="suaveplan",
            description="Width, height and an empty latent for an aspect ratio and a size in megapixels.",
            # web/aspect.js puts a list of standard ratios above x and y, which fills them in
            inputs=[
                io.Int.Input("x", default=1, min=1, max=10000),
                io.Int.Input("y", default=1, min=1, max=10000),
                io.Float.Input("megapixels", default=1.0, min=0.1, max=16.0, step=0.01, tooltip="1.0 is 1024 x 1024."),
                io.Int.Input("multiple", default=8, min=8, max=128, step=8,
                             tooltip="Width and height are rounded to a multiple of this."),
                io.Image.Input("image", optional=True,
                               tooltip="When connected, the standard ratio closest to this picture is used, not x and y."),
            ],
            outputs=[
                SuaveplanPipe.Output(display_name="pipe"),
                io.Int.Output(display_name="width"),
                io.Int.Output(display_name="height"),
                io.Float.Output(display_name="megapixels"),
                io.Latent.Output(display_name="latent_image"),
            ],
        )

    @classmethod
    def execute(cls, x: int, y: int, megapixels: float, multiple: int, image: io.Image.Type | None = None):
        ui = None
        if image is not None:
            tall, wide = image.shape[1:3]
            sides = [[int(side) for side in ratio.split(":")] for ratio in RATIOS]
            # compared in logarithms, so that turning the picture turns the ratio
            x, y = min(sides, key=lambda ratio: abs(math.log(wide * ratio[1] / (tall * ratio[0]))))
            # web/aspect.js fills this into x, y and its list
            ui = {"aspect_ratio": [f"{x}:{y}"]}
        # the same arithmetic as ComfyUI's Resolution Selector
        scale = math.sqrt(megapixels * 1024 * 1024 / (x * y))
        width, height = (max(multiple, round(side * scale / multiple) * multiple) for side in (x, y))
        # of the size as rounded, which is what comes out
        megapixels = round(width * height / (1024 * 1024), 3)
        pipe = {"aspect_ratio": f"{x}:{y}", "x": x, "y": y, "multiple": multiple, "width": width, "height": height,
                "megapixels": megapixels}
        latent = nodes.EmptyLatentImage().generate(width, height)[0]
        return io.NodeOutput(pipe, width, height, megapixels, latent, ui=ui)
