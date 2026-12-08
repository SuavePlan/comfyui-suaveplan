"""The sealed file, format 2, and format 1 for reading. It is a noise picture holding, after the text SPSEAL2:

    key tag (16) | info length (4) | thumbnail length (4) | image length (8) | sealed info | sealed thumbnail |
    sealed image | random padding

The three parts are each sealed to the public key. Format 1 held the sealed image alone."""
import hashlib
import os
import struct
from typing import NamedTuple

from nacl.exceptions import CryptoError
from nacl.public import PublicKey, SealedBox

from . import image_formats

HEADER = struct.Struct(">16sIIQ")
# the salt of the package name, the file's times in nanoseconds, and the length of the name that follows
INFO = struct.Struct(">16sqqH")
# the info block is always this long before sealing, so that its size does not tell how long the name is
INFO_SIZE = 2048
TAG_SALT = 8


class Info(NamedTuple):
    name: str
    mtime_ns: int
    atime_ns: int
    salt: bytes


class Sealed(NamedTuple):
    """A file taken apart, its parts still sealed. Format 1 has no tag, info or thumbnail."""
    version: int
    tag: bytes | None
    info: bytes
    thumbnail: bytes
    image: bytes


class WrongKey(ValueError):
    pass


def new_salt():
    return os.urandom(16)


def _tag_check(salt, public_key):
    return hashlib.sha256(salt + public_key).digest()[:8]


def key_tag(public_key):
    """Tells whoever holds the key that a file is theirs, and nobody else that two files share a key."""
    salt = os.urandom(TAG_SALT)
    return salt + _tag_check(salt, public_key)


def key_state(sealed, public_key):
    """"mine" for a file sealed to this public key, "other" for one sealed to another, "old" for one with no tag."""
    if sealed.tag is None:
        return "old"
    return "mine" if sealed.tag[TAG_SALT:] == _tag_check(sealed.tag[:TAG_SALT], public_key) else "other"


def package_name(salt, name):
    return hashlib.sha256(salt + name.encode()).hexdigest()[:32] + ".png"


def seal_file(public_key, plain, info, thumbnail=b""):
    """plain, with the info and thumbnail, as the bytes of a sealed file."""
    box = SealedBox(PublicKey(public_key))
    name = info.name.encode()
    if len(name) > INFO_SIZE - INFO.size:
        raise ValueError("That file name is too long to keep in a sealed file.")
    sealed_info = box.encrypt((INFO.pack(info.salt, info.mtime_ns, info.atime_ns, len(name)) + name).ljust(INFO_SIZE, b"\0"))
    sealed_thumbnail = box.encrypt(thumbnail) if thumbnail else b""
    sealed_image = box.encrypt(plain)
    header = HEADER.pack(key_tag(public_key), len(sealed_info), len(sealed_thumbnail), len(sealed_image))
    return image_formats.pack_noise(header + sealed_info + sealed_thumbnail + sealed_image)


def _parts(body):
    """The tag, info, thumbnail and image length of a format 2 body, with what follows the thumbnail; None when the
    body ends before the thumbnail does."""
    if len(body) < HEADER.size:
        return None
    tag, info_size, thumbnail_size, image_size = HEADER.unpack_from(body)
    info_end = HEADER.size + info_size
    thumbnail_end = info_end + thumbnail_size
    if thumbnail_end > len(body):
        return None
    return tag, body[HEADER.size:info_end], body[info_end:thumbnail_end], image_size, body[thumbnail_end:]


def parse(png):
    """The parts of a sealed file, still sealed. A ValueError says it is none."""
    version, body = image_formats.unpack_noise(png)
    if version == 1:
        return Sealed(1, None, b"", b"", body)
    parts = _parts(body)
    if parts is None or len(parts[4]) < parts[3]:
        raise ValueError(image_formats.NOT_SEALED)
    tag, info, thumbnail, image_size, rest = parts
    return Sealed(2, tag, info, thumbnail, rest[:image_size])


def read_head(path):
    """The parts of a sealed file that come first, without its image, which is left empty. Only the start of the file is
    read, unless it is not in the form this version writes."""
    with open(path, "rb") as f:
        start = image_formats.read_noise_start(f) or b""
        version, body = image_formats.NOISE_HEADERS.get(start[:8]), start[8:]
        if version == 1:
            return Sealed(1, None, b"", b"", b"")
        if version == 2 and (parts := _parts(body)):
            tag, info, thumbnail, _, _ = parts
            return Sealed(2, tag, info, thumbnail, b"")
        f.seek(0)
        return parse(f.read())._replace(image=b"")


def _open(sealed, key, data):
    try:
        return SealedBox(key).decrypt(data)
    except CryptoError:
        if key_state(sealed, bytes(key.public_key)) == "other":
            raise WrongKey("This picture was sealed with another key.") from None
        raise


def open_image(sealed, key):
    return _open(sealed, key, sealed.image)


def open_thumbnail(sealed, key):
    return _open(sealed, key, sealed.thumbnail) if sealed.thumbnail else b""


def open_info(sealed, key):
    if sealed.version == 1:
        raise ValueError("This picture was sealed before names were kept in it.")
    plain = _open(sealed, key, sealed.info)
    salt, mtime_ns, atime_ns, length = INFO.unpack_from(plain)
    return Info(plain[INFO.size:INFO.size + length].decode(), mtime_ns, atime_ns, salt)
