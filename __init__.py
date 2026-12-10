from comfy_api.latest import ComfyExtension, io
from server import PromptServer

from .aspect_ratio.aspect_node import SuaveplanAspectRatio
from .concatenate.concatenate_node import SuaveplanConcatenate
from .country_locale.locale_node import SuaveplanLocale
from .debug.debug_node import SuaveplanDebug
from .lora.lora_nodes import SuaveplanLoraApply, SuaveplanLoraStack
from .luminance_difference.luminance_difference_node import SuaveplanLuminanceDifference
from .mask_color.mask_color_node import SuaveplanMaskImageColor
from .prompt.prompt_node import SuaveplanPrompt
from .random_line.random_line_node import SuaveplanRandomLine
from .sealed_images import gallery, key_routes
from .sealed_images.sealed_nodes import SuaveplanLoadImage, SuaveplanSaveImage

WEB_DIRECTORY = "./web"


class SuaveplanExtension(ComfyExtension):
    async def on_load(self):
        key_routes.add_routes(PromptServer.instance)
        gallery.add_routes(PromptServer.instance)

    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [SuaveplanPrompt, SuaveplanConcatenate, SuaveplanLocale, SuaveplanAspectRatio, SuaveplanRandomLine,
                SuaveplanLoraStack, SuaveplanLoraApply, SuaveplanMaskImageColor, SuaveplanLuminanceDifference,
                SuaveplanLoadImage, SuaveplanSaveImage, SuaveplanDebug]


async def comfy_entrypoint() -> SuaveplanExtension:
    return SuaveplanExtension()
