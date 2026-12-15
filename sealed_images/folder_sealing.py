"""Encrypting and decrypting every file of a folder, each where it lies."""
import logging
import os
from io import BytesIO

from PIL import Image

from . import sealed_file, sealed_keys, thumbnails
from .filenames import hidden_name
from .folder_access import is_link
from .image_formats import is_sealed

ACTIONS = ("encrypt", "decrypt", "upgrade")


def _key_state(path, public_key):
    """Whose key a sealed file is sealed to, as sealed_file.key_state says, or None for one that cannot be read."""
    try:
        return sealed_file.key_state(sealed_file.read_head(path), public_key)
    except (OSError, ValueError):
        return None


def scan(folder, action, types=(), subfolders=True, max_bytes=None, public_key=None):
    """What an action would change in the folder: its file paths, those skipped and why, their size and file types.
    For the sealed files that Decrypt and Upgrade look at, public_key tells how many are sealed to it, to another key or in
    the first format, which has no key tag."""
    if action not in ACTIONS:
        raise ValueError(f"Unknown action: {action}.")
    encrypt = action == "encrypt"
    root = os.path.realpath(folder)
    found = {"paths": [], "skipped": [], "bytes": 0, "extensions": {}, "keys": {"mine": 0, "other": 0, "old": 0}}
    for parent, folders, names in os.walk(root):
        folders[:] = [name for name in folders if subfolders and not is_link(os.path.join(parent, name))]
        for name in names:
            path = os.path.join(parent, name)
            extension = os.path.splitext(name)[1][1:].lower()
            if is_link(path) or (encrypt and extension not in types):
                continue
            size = os.path.getsize(path)
            if not size or is_sealed(path) == encrypt:
                continue
            name = os.path.relpath(path, root).replace(os.sep, "/")
            if encrypt and max_bytes is not None and size > max_bytes:
                found["skipped"].append((name, "over the size limit"))
                continue
            if not encrypt:
                state = _key_state(path, public_key)
                if state:
                    found["keys"][state] += 1
                if action == "upgrade" and state != "old":
                    continue
                if state == "other":
                    found["skipped"].append((name, "sealed with another key"))
                    continue
            found["paths"].append(path)
            found["bytes"] += size
            if encrypt:
                found["extensions"][extension] = found["extensions"].get(extension, 0) + 1
    return found


def _unused_path(target, package):
    """target, or the first of its name_1.ext, name_2.ext and so on that no file has. The package itself counts as free."""
    stem, extension = os.path.splitext(target)
    number = 0
    while os.path.exists(target) and os.path.normcase(target) != os.path.normcase(package):
        number += 1
        target = f"{stem}_{number}{extension}"
    return target


def _corrected_name(name, data):
    # the first version of SuavePlan Save Image named its files .png whatever the format inside
    stem, extension = os.path.splitext(name)
    if extension.lower() != ".png":
        return name
    if data.startswith(b"\xff\xd8\xff"):
        return stem + ".jpg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return stem + ".webp"
    return name


def _decrypted_path(path, data):
    folder, name = os.path.split(path)
    return _unused_path(os.path.join(folder, _corrected_name(name, data)), path)


def _original_path(package, name):
    """Where the file of a package goes: beside it, under its original name."""
    # anyone with the public key can write a name, so one that is not a file's own is refused
    if name in ("", ".", "..") or name != os.path.basename(name):
        raise ValueError("The name inside this file is not a file name.")
    return _unused_path(os.path.join(os.path.dirname(package), name), package)


def _check(png, key, plain, info, thumbnail):
    """The new file must open with the private key to what went into it."""
    sealed = sealed_file.parse(png)
    read_back = (sealed_file.open_image(sealed, key), sealed_file.open_info(sealed, key), sealed_file.open_thumbnail(sealed, key))
    if read_back != (plain, info, thumbnail):
        raise ValueError("The encrypted file did not read back as what went into it.")
    if thumbnail:
        Image.open(BytesIO(thumbnail)).load()


def _change_file(path, action, key, hide_names):
    stat = os.stat(path)
    with open(path, "rb") as f:
        data = f.read()
    times = (stat.st_atime_ns, stat.st_mtime_ns)
    folder, current = os.path.split(path)
    if action == "decrypt":
        sealed = sealed_file.parse(data)
        changed = sealed_file.open_image(sealed, key)
        if sealed.version == 1:
            target = _decrypted_path(path, changed)
        else:
            info = sealed_file.open_info(sealed, key)
            target, times = _original_path(path, info.name), (info.atime_ns, info.mtime_ns)
    else:
        name = current
        if action == "upgrade":
            data = sealed_file.open_image(sealed_file.parse(data), key)
            name = _corrected_name(current, data)
        salt, package = hidden_name(folder, name) if hide_names else (sealed_file.new_salt(), current)
        info = sealed_file.Info(name, stat.st_mtime_ns, stat.st_atime_ns, salt)
        thumbnail = thumbnails.of_file(data, name)
        changed = sealed_file.seal_file(sealed_keys.public_key_bytes(), data, info, thumbnail)
        # with the private key at hand, the original is only replaced by something it is seen to open
        if key:
            _check(changed, key, data, info, thumbnail)
        target = os.path.join(folder, package)
    sealed_keys.write_whole(target, changed, times)
    # a crash before this leaves both files
    if os.path.normcase(target) != os.path.normcase(path):
        os.remove(path)


def change_files(folder, paths, action, key, hide_names, progress):
    """Encrypt or decrypt paths, counting in progress["done"] and listing in progress["failed"].
    key is the private key, or None to encrypt while it is locked.
    Stops after the file in hand when progress["cancel"] is set."""
    for number, path in enumerate(paths, 1):
        try:
            _change_file(path, action, key, hide_names)
        # one bad file must not stop the rest: it is left as it was and listed
        except Exception as e:
            name = os.path.relpath(path, os.path.realpath(folder)).replace(os.sep, "/")
            # the log never says what a file was called: a package is named by its own name, a plain file by its place
            label = os.path.basename(path) if action == "decrypt" else f"file {number} of {len(paths)}"
            logging.warning(f"SuavePlan: {label} was left as it was: {type(e).__name__}")
            progress["failed"].append(f"{name}: {e}")
        progress["done"] += 1
        if progress["cancel"]:
            progress["cancelled"] = True
            break
    progress["running"] = False
