"""The small picture kept in a sealed file, so that a gallery can show it without opening the file itself."""
import os
from io import BytesIO

import av
from PIL import Image, ImageOps

THUMB_SIDE = 256
UNREADABLE = (OSError, SyntaxError, ValueError, Image.DecompressionBombError)
# the files whose thumbnail is their first frame, and what each is served as
VIDEOS = {"mp4": "video/mp4", "webm": "video/webm", "mov": "video/quicktime", "mkv": "video/x-matroska"}


def _shrunk(picture):
    thumbnail = ImageOps.exif_transpose(picture)
    thumbnail.thumbnail((THUMB_SIDE, THUMB_SIDE))
    data = BytesIO()
    thumbnail.save(data, "WEBP", quality=80)
    return data.getvalue()


def from_picture(picture):
    """The picture as WebP bytes, at most THUMB_SIDE on its longest side, with its orientation applied and nothing else
    of its metadata. Empty when the picture is no larger than that."""
    return _shrunk(picture) if max(picture.size) > THUMB_SIDE else b""


def of(data):
    """from_picture of the picture in data, empty when data is none or one too large to open."""
    try:
        with Image.open(BytesIO(data)) as picture:
            return from_picture(picture)
    except UNREADABLE:
        return b""


def of_video(source):
    """The first frame of the video at source, a path or a file, made small as a picture is. It is made whatever its size,
    as a video cannot stand for itself. Empty when there is no frame to be had."""
    try:
        with av.open(source) as video:
            for frame in video.decode(video=0):
                # turned as a player turns it
                return _shrunk(frame.to_image().rotate(frame.rotation, expand=True))
    # a LookupError is a file with no video in it
    except (LookupError, av.FFmpegError, *UNREADABLE):
        pass
    return b""


def of_file(data, name):
    """The thumbnail of a file called name that holds data: of a video's first frame, or else of the picture in it."""
    return of_video(BytesIO(data)) if os.path.splitext(name)[1][1:].lower() in VIDEOS else of(data)
