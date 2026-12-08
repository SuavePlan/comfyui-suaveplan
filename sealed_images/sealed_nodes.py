import hashlib
import json
import math
import os
import time
from datetime import datetime
from io import BytesIO

import numpy as np
import torch
from PIL import Image

import comfy.model_management
import comfy.utils
import folder_paths
import nodes
from comfy.cli_args import args
from comfy_api.latest import InputImpl, io

from ..prompt.prompt_node import names_input, variable_inputs
from ..prompt.templating import named
from . import sealed_file, sealed_keys, thumbnails
from .filenames import hidden_name, next_number, remember_number, resolve_prefix
from .image_formats import encode, is_sealed

# the preview's longest side, so that a large batch stays a picture the browser can show
PREVIEW_SIDE = 4096


def to_picture(image):
    return Image.fromarray(np.clip(255.0 * image.cpu().numpy(), 0, 255).astype(np.uint8))


def show_preview(pictures):
    """Show pictures of one size on the running node, from memory so that nothing unencrypted is written."""
    # a node is shown only one such picture, so a batch is laid out as a grid
    columns = math.ceil(math.sqrt(len(pictures)))
    for picture in pictures:
        picture.thumbnail((PREVIEW_SIDE // columns, PREVIEW_SIDE // columns))
    width, height = pictures[0].size
    grid = Image.new(pictures[0].mode, (columns * width, math.ceil(len(pictures) / columns) * height))
    for number, picture in enumerate(pictures):
        grid.paste(picture, (number % columns * width, number // columns * height))
    comfy.utils.ProgressBar(1).update_absolute(1, preview=("PNG", grid, None))


class SuaveplanLoadImage(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        folder = folder_paths.get_input_directory()
        # by name first, which spares reading pictures to see whether they are encrypted ones
        files = sorted(entry.name for entry in os.scandir(folder) if entry.is_file() and
                       (folder_paths.filter_files_content_types([entry.name], ["image"]) or is_sealed(entry.path)))
        return io.Schema(
            node_id="SuaveplanLoadImage",
            display_name="SuavePlan Load Image",
            category="suaveplan",
            description="Load an image from the input folder. An encrypted one needs the private key unlocked.",
            inputs=[io.Combo.Input("image", options=files, upload=io.UploadType.image)],
            outputs=[io.Image.Output(), io.Mask.Output()],
        )

    @classmethod
    def execute(cls, image: str):
        path = folder_paths.get_annotated_filepath(image)
        if not is_sealed(path):
            return io.NodeOutput(*nodes.LoadImage().load_image(image))
        with open(path, "rb") as f:
            data = sealed_keys.open_file(sealed_file.parse(f.read()))

        # the same decoding as the standard loader, from memory so nothing unencrypted is written
        components = InputImpl.VideoFromFile(BytesIO(data)).get_components()
        dtype = comfy.model_management.intermediate_dtype()
        device = comfy.model_management.intermediate_device()
        images = components.images.to(device=device, dtype=dtype)
        if components.alpha is None:
            mask = torch.zeros((images.shape[0], 64, 64), dtype=dtype, device=device)
        else:
            mask = (1.0 - components.alpha[..., -1]).to(device=device, dtype=dtype)
        # ComfyUI drops the picture laid over a node's box when the node starts, so it is sent again
        shown = images[0]
        if components.alpha is not None:
            shown = torch.cat((shown, components.alpha[0, ..., -1:].to(shown)), dim=-1)
        show_preview([to_picture(shown)])
        return io.NodeOutput(images, mask)

    @classmethod
    def fingerprint_inputs(cls, image: str):
        path = folder_paths.get_annotated_filepath(image)
        with open(path, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        # an encrypted picture includes the lock, so that it is not handed out from the cache once the key is locked
        return f"{sealed_keys.is_unlocked()} {digest}" if is_sealed(path) else digest

    @classmethod
    def validate_inputs(cls, image: str):
        if not folder_paths.exists_annotated_filepath(image):
            return f"Invalid image file: {image}"
        return True


class SuaveplanSaveImage(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="SuaveplanSaveImage",
            display_name="SuavePlan Save Image",
            category="suaveplan",
            description="Save images to the output folder, encrypted to your public key, as pictures of noise.",
            inputs=[
                io.Image.Input("images"),
                variable_inputs(),
                io.String.Input("filename_prefix", default="{{YYYY-MM-dd}}/ComfyUI_", dynamic_prompts=False,
                                tooltip="Takes {{variables}} from the connected inputs, and dates made of "
                                        "YYYY MM dd HH mm ss."),
                io.DynamicCombo.Input("format", options=[
                    io.DynamicCombo.Option("webp", [
                        io.Boolean.Input("lossless", default=False),
                        io.Int.Input("quality", default=90, min=0, max=100),
                        io.Int.Input("method", default=4, min=0, max=6, tooltip="Higher is slower and smaller."),
                    ]),
                    io.DynamicCombo.Option("png", [io.Int.Input("compress_level", default=4, min=0, max=9)]),
                    io.DynamicCombo.Option("jpg", [
                        io.Int.Input("quality", default=95, min=1, max=100),
                        io.Boolean.Input("progressive", default=False),
                    ]),
                ]),
                names_input(),
                # after names, so that the values saved in earlier workflows stay where they were
                io.Boolean.Input("preview", default=True, optional=True,
                                 tooltip="Show the picture on this node before it is encrypted."),
                io.Boolean.Input("hide_file_names", default=True, optional=True,
                                 tooltip="Name each file by a hash, so that its name tells nothing. The real name is kept "
                                         "inside the file, and decrypting a folder gives it back."),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, images, filename_prefix: str, format: dict, inputs: dict | None = None, names: str = "",
                preview: bool = True, hide_file_names: bool = True):
        # before anything is created: without a public key nothing is written
        public_key = sealed_keys.public_key_bytes()
        prefix = resolve_prefix(filename_prefix, named(inputs or {}, names), datetime.now())
        folder, filename, counter, _, _ = folder_paths.get_save_image_path(
            prefix, folder_paths.get_output_directory(), images[0].shape[1], images[0].shape[0])
        if hide_file_names:
            # the files no longer show the numbers taken
            counter = next_number(folder, filename, counter)

        metadata = {}
        if not args.disable_metadata:
            if cls.hidden.prompt is not None:
                metadata["prompt"] = json.dumps(cls.hidden.prompt)
            for key, value in (cls.hidden.extra_pnginfo or {}).items():
                metadata[key] = json.dumps(value)

        shown = []
        for batch_number, image in enumerate(images):
            picture = to_picture(image)
            stem = f"{filename.replace('%batch_num%', str(batch_number))}_{counter:05}_"
            original = f"{stem}.{format['format']}"
            salt, name = hidden_name(folder, original) if hide_file_names else (sealed_file.new_salt(), f"{stem}.png")
            now = time.time_ns()
            with open(os.path.join(folder, name), "wb") as f:
                f.write(sealed_file.seal_file(public_key, encode(picture, format, metadata),
                                              sealed_file.Info(original, now, now, salt), thumbnails.from_picture(picture)))
            if hide_file_names:
                remember_number(folder, filename, counter)
            counter += 1
            if preview:
                shown.append(picture)
        # once all are saved: ComfyUI's page can drop a preview that arrives as the node starts
        if shown:
            show_preview(shown)
        return io.NodeOutput()
