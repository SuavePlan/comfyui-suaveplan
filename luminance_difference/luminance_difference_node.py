import comfy.utils
from comfy_api.latest import io

# how bright red, green and blue each look, as parts of white (Rec. 709)
LUMINANCE = (0.2126, 0.7152, 0.0722)


class SuaveplanLuminanceDifference(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="SuaveplanLuminanceDifference",
            display_name="SuavePlan Luminance Difference",
            category="suaveplan",
            description="How far two pictures differ in brightness: black where they match, white where they differ most.",
            inputs=[
                io.Image.Input("image1"),
                io.Image.Input("image2", tooltip="Resized to the size of image1, cropped to its shape first if that differs."),
                io.Boolean.Input("invert", default=False, tooltip="White where they match, black where they differ most."),
            ],
            outputs=[io.Image.Output(display_name="image")],
        )

    @classmethod
    def execute(cls, image1, image2, invert: bool):
        if image2.shape[1:3] != image1.shape[1:3]:
            image2 = comfy.utils.common_upscale(image2.movedim(-1, 1), image1.shape[2], image1.shape[1],
                                                "bilinear", "center").movedim(1, -1)
        count = max(len(image1), len(image2))
        weights = image1.new_tensor(LUMINANCE)
        first, second = (comfy.utils.repeat_to_batch_size(image, count)[..., :3] @ weights for image in (image1, image2))
        difference = (first - second).abs()
        if invert:
            difference = 1 - difference
        return io.NodeOutput(difference.unsqueeze(-1).repeat(1, 1, 1, 3))
