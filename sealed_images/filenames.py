import hashlib
import json
import os
import re

from ..prompt.templating import BRACED, substitute
from . import sealed_file, sealed_keys

NUMBERS = "numbers.json"
CODES = {"YYYY": "%Y", "MM": "%m", "dd": "%d", "HH": "%H", "mm": "%M", "ss": "%S"}
CODE = re.compile("|".join(CODES))
# date codes and the punctuation that may sit between them
DATE = re.compile(rf"(?:{CODE.pattern}|[-_ .:/\\])+")
# characters Windows does not allow in a file name
FORBIDDEN = re.compile(r'[<>:"|?*\x00-\x1f]')
LONGEST_PART = 150


def resolve_prefix(prefix, variables, now):
    """Fill in the {{variables}} and {{date codes}} of a filename prefix."""
    def replace(match):
        found = substitute(match.group(0), variables)
        if found != match.group(0):
            # only a "/" typed in the box makes a folder
            return re.sub(r"[/\\]", "_", found)
        text = match.group(1).strip()
        if DATE.fullmatch(text) and CODE.search(text):
            return CODE.sub(lambda code: now.strftime(CODES[code.group(0)]), text)
        return found

    parts = re.split(r"[/\\]", FORBIDDEN.sub("_", BRACED.sub(replace, prefix)))
    parts = [part[:LONGEST_PART] for part in parts if part]
    # ComfyUI adds its own "_" before the counter
    if parts:
        parts[-1] = parts[-1].rstrip("_") or parts[-1]
    return "/".join(parts)


def _numbers():
    path = sealed_keys.key_directory() / NUMBERS
    return json.loads(path.read_text()) if path.is_file() else {}


def _numbers_key(folder, prefix):
    # hashed, so that the file does not say what the pictures are called
    return hashlib.sha256(f"{os.path.normcase(os.path.realpath(folder))}\0{prefix}".encode()).hexdigest()


def next_number(folder, prefix, found):
    """The number for the next picture of a prefix: found, which counts the pictures the folder shows by name, or the one
    after the last that was saved under a hidden name, whichever is larger."""
    return max(found, _numbers().get(_numbers_key(folder, prefix), 0) + 1)


def remember_number(folder, prefix, last):
    numbers = _numbers()
    numbers[_numbers_key(folder, prefix)] = last
    sealed_keys.key_directory().mkdir(parents=True, exist_ok=True)
    sealed_keys.write_whole(sealed_keys.key_directory() / NUMBERS, json.dumps(numbers).encode())


def hidden_name(folder, original):
    """A salt, and the name a file of original gets from it, that no file in the folder has yet."""
    while True:
        salt = sealed_file.new_salt()
        name = sealed_file.package_name(salt, original)
        if not os.path.exists(os.path.join(folder, name)):
            return salt, name
