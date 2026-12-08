"""Sealed files for the tests of whatever reads them."""
import math
import struct
from io import BytesIO

import av
import numpy as np
from nacl.public import PublicKey, SealedBox
from PIL import Image
from PIL.PngImagePlugin import PngInfo

import load_pack  # noqa: F401
from suaveplan.sealed_images import sealed_file, sealed_keys


def format1(ciphertext):
    """A file as the first version of the format wrote it, built by hand so that no production code stands in for it."""
    pixels = b"SPSEAL1:" + len(ciphertext).to_bytes(8, "big") + ciphertext
    side = math.isqrt((len(pixels) - 1) // 3) + 1
    marker = PngInfo()
    marker.add(b"spSl", b"")
    png = BytesIO()
    Image.frombytes("RGB", (side, side), pixels.ljust(side * side * 3, b"\0")).save(png, "PNG", pnginfo=marker, compress_level=0)
    return png.getvalue()


def opened(data):
    return Image.open(BytesIO(data))


def copied(png, mode="RGB"):
    """png's picture saved afresh, as a copy made by way of the clipboard is: without the marker."""
    copy = BytesIO()
    opened(png).convert(mode).save(copy, "PNG")
    return copy.getvalue()


def video(size=(320, 180), container="mp4", metadata=None):
    """A short clip as ComfyUI writes one, its first frame red and the next green."""
    data = BytesIO()
    # without this an mp4 or mov drops the workflow; the others know no such option
    options = {"movflags": "use_metadata_tags"} if container in ("mp4", "mov") else {}
    with av.open(data, "w", format=container, options=options) as output:
        output.metadata.update(metadata or {})
        stream = output.add_stream("libvpx-vp9" if container == "webm" else "libx264", rate=5)
        stream.width, stream.height = size
        stream.pix_fmt = "yuv420p"
        for colour in ("red", "lime"):
            output.mux(stream.encode(av.VideoFrame.from_image(Image.new("RGB", size, colour))))
        output.mux(stream.encode(None))
    return data.getvalue()


def sound(container="flac", metadata=None):
    """A short silence as ComfyUI saves one."""
    data = BytesIO()
    with av.open(data, "w", format=container) as output:
        output.metadata.update(metadata or {})
        codec = {"flac": "flac", "mp3": "libmp3lame", "opus": "libopus"}[container]
        stream = output.add_stream(codec, rate=48000, layout="mono")
        frame = av.AudioFrame.from_ndarray(np.zeros((1, 4800), np.float32), format="flt", layout="mono")
        frame.sample_rate = 48000
        output.mux(stream.encode(frame))
        output.mux(stream.encode(None))
    return data.getvalue()


def turned(mp4):
    """mp4 marked to be shown a quarter turn clockwise, as a phone marks what it films upright."""
    # the matrix of the track header: 44 bytes on from the box's name
    start = mp4.index(b"tkhd") + 44
    matrix = struct.pack(">9i", 0, 1 << 16, 0, -(1 << 16), 0, 0, 0, 0, 1 << 30)
    return mp4[:start] + matrix + mp4[start + len(matrix):]


def info(name="a.png"):
    return sealed_file.Info(name, 1_700_000_000_000_000_000, 1_700_000_001_000_000_000, bytes(range(16)))


def sealed(plain, name="a.png", thumbnail=b""):
    """A format 2 file for the stored public key."""
    return sealed_file.seal_file(sealed_keys.public_key_bytes(), plain, info(name), thumbnail)


def sealed_format1(plain):
    """A format 1 file for the stored public key."""
    return format1(SealedBox(PublicKey(sealed_keys.public_key_bytes())).encrypt(plain))
