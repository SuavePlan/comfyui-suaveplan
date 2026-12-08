"""Picture encoding with the workflow metadata inside, reading it back, and the noise picture around the encrypted
result."""
import json
import math
import os
import struct
import zlib
from io import BytesIO

from PIL import Image
from PIL.PngImagePlugin import PngImageFile, PngInfo

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# the most that one image data chunk of a noise picture holds
IDAT_SIZE = 65536
# ComfyUI reads no workflow from a JPEG, and a large one does not fit in its EXIF, so it follows the picture
JPG_METADATA = b"\nSuavePlan metadata\n"
# starts the pixels of an encrypted file: what is written goes on with what sealed_file packs; format 1, which is only read,
# with the length of the data
NOISE_HEADER = b"SPSEAL2:"
NOISE_HEADERS = {b"SPSEAL1:": 1, NOISE_HEADER: 2}
NOT_SEALED = "Not a SuavePlan encrypted picture."
# a private chunk right after the PNG header, so that an encrypted file is known without decoding it
MARKER_CHUNK = b"spSl"


def encode(image, options, metadata):
    """image as bytes in the chosen format; metadata maps names such as "workflow" to JSON strings."""
    data = BytesIO()
    if options["format"] == "png":
        info = PngInfo()
        for key, value in metadata.items():
            info.add_text(key, value)
        image.save(data, "PNG", pnginfo=info, compress_level=options["compress_level"])
    elif options["format"] == "webp":
        # where ComfyUI looks: the prompt in tag 0x0110, anything else counting down from 0x010F
        exif = Image.Exif()
        tag = 0x010F
        for key, value in metadata.items():
            if key == "prompt":
                exif[0x0110] = f"{key}:{value}"
            else:
                exif[tag] = f"{key}:{value}"
                tag -= 1
        image.save(data, "WEBP", exif=exif, lossless=options["lossless"], quality=options["quality"],
                   method=options["method"])
    else:
        image.convert("RGB").save(data, "JPEG", quality=options["quality"], progressive=options["progressive"])
        if metadata:
            data.write(JPG_METADATA + json.dumps(metadata).encode())
    return data.getvalue()


def read_metadata(data):
    image = Image.open(BytesIO(data))
    if image.format == "PNG":
        return dict(image.text)
    if image.format == "WEBP":
        return dict(value.split(":", 1) for value in image.getexif().values() if isinstance(value, str) and ":" in value)
    _, found, metadata = data.rpartition(JPG_METADATA)
    return json.loads(metadata) if found else {}


def _chunk(kind, data):
    return len(data).to_bytes(4, "big") + kind + data + zlib.crc32(data, zlib.crc32(kind)).to_bytes(4, "big")


def _noise_png(pixels):
    """pixels, filled up with noise, as a square PNG, which opens anywhere and shows noise. Written here rather than
    by Pillow, which filters the rows: with none, the start of the file can be read without a PNG library."""
    side = math.isqrt((len(pixels) - 1) // 3) + 1  # three bytes a pixel, rounded up
    pixels += os.urandom(side * side * 3 - len(pixels))
    row = 3 * side
    # noise does not compress
    data = zlib.compress(b"".join(b"\0" + pixels[start:start + row] for start in range(0, len(pixels), row)), 0)
    return (PNG_SIGNATURE + _chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)) + _chunk(MARKER_CHUNK, b"")
            + b"".join(_chunk(b"IDAT", data[start:start + IDAT_SIZE]) for start in range(0, len(data), IDAT_SIZE))
            + _chunk(b"IEND", b""))


def pack_noise(body):
    return _noise_png(NOISE_HEADER + body)


def is_sealed(path):
    with open(path, "rb") as f:
        head = f.read(41)
        # the chunk's name follows the signature (8 bytes), the header chunk (25) and its own length (4)
        if head[37:] == MARKER_CHUNK:
            return True
        # A copy made of the picture rather than of the file has lost the marker and is known by its pixels. Ours is
        # a square PNG that does not compress, which spares reading nearly every other file.
        side = head[16:20]
        if not (head.startswith(b"\x89PNG") and head[20:24] == side
                and os.path.getsize(path) >= 3 * int.from_bytes(side, "big") ** 2):
            return False
        try:
            unpack_noise(head + f.read())
        except (OSError, ValueError):
            return False
    return True


def _noise_pixels(png):
    try:
        # not Image.open, which refuses a picture as big as a large file makes
        image = PngImageFile(BytesIO(png))
        # noise does not compress, so a header claiming more than the file holds is not one of them
        if image.width * image.height * 3 > len(png):
            raise ValueError(NOT_SEALED)
        # a copy made by way of the clipboard may have gained an alpha channel
        if image.mode == "RGBA":
            image = image.convert("RGB")
        return image.tobytes()
    except SyntaxError as e:
        raise ValueError(NOT_SEALED) from e


def read_noise_start(f):
    """The pixels held by the first image data chunk of a noise picture, from the open file f and without reading
    further, or None for any other file. Ours opens with the marker and its rows have no filter, so the pixels are the
    rows without their first byte; the pixels end at a row that has one."""
    # signature, header chunk and marker chunk, then the first image data chunk's length and name
    head = f.read(53)
    length = int.from_bytes(head[45:49], "big")
    # 8-bit RGB, not interlaced
    if not (head[:16] == PNG_SIGNATURE + b"\0\0\0\rIHDR" and head[24:29] == b"\x08\x02\0\0\0"
            and head[33:41] == b"\0\0\0\0" + MARKER_CHUNK and head[49:] == b"IDAT" and length <= IDAT_SIZE):
        return None
    try:
        rows = zlib.decompressobj().decompress(f.read(length))
    except zlib.error:
        return None
    row = 1 + 3 * int.from_bytes(head[16:20], "big")
    pixels = []
    for start in range(0, len(rows) - row + 1, row):
        if rows[start]:
            break
        pixels.append(rows[start + 1:start + row])
    return b"".join(pixels)


def unpack_noise(png):
    """The format of a noise picture and what its pixels hold after the format's text: for format 1 the data, for
    format 2 everything that follows, padding included."""
    pixels = _noise_pixels(png)
    version = NOISE_HEADERS.get(pixels[:len(NOISE_HEADER)])
    if version is None:
        raise ValueError(NOT_SEALED)
    body = pixels[len(NOISE_HEADER):]
    if version == 1:
        return 1, body[8:8 + int.from_bytes(body[:8], "big")]
    return 2, body
