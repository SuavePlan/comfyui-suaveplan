"""Which folders a folder job may work on, and the folder listing the page's browser shows."""
import os

import folder_paths

from . import sealed_keys

NOT_A_FOLDER = "That is not a folder on this computer."
NOT_WHOLE = "Give the whole path of the folder, from its drive or the root down."
KEYS = "Your encryption keys are in, under or around this folder, and a job here could damage them."
USER = "This folder is, holds or lies inside ComfyUI's user folder, with its settings and saved workflows."
MODELS = "ComfyUI loads its models and custom nodes from here, and encrypting them would break it."
INSTALL = "This folder is, holds or lies inside the ComfyUI install, and encrypting it would stop ComfyUI from running."
SYSTEM = "This is an operating system folder, and encrypting it would break the computer."
HOME = "This is your home folder itself, with everything in it. Pick a folder inside it, like Pictures."
ROOT = "This is the top of a drive, with the whole computer under it. Pick a folder inside it."


def inside(path, folder):
    """True when path is folder, or lies inside it."""
    path, folder = os.path.normcase(path), os.path.normcase(folder)
    return path == folder or path.startswith(os.path.join(folder, ""))


def is_link(path):
    # true of a Windows junction too, which os.walk would otherwise follow out of the folder
    return os.path.normcase(os.path.realpath(path)) != os.path.normcase(path)


def _system_folders():
    if os.name == "nt":
        names = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")
        return [path for path in map(os.environ.get, names) if path]
    return ["/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/sbin", "/sys", "/usr", "/var"]


def _refuser():
    """A function giving the reason a real path is refused, or None. The rules are read once, for a whole listing."""
    zones = [os.path.realpath(path) for path in (folder_paths.get_output_directory(), folder_paths.get_input_directory(),
                                                 folder_paths.get_temp_directory())]
    home = os.path.realpath(os.path.expanduser("~"))
    registered = [path for paths, _ in folder_paths.folder_names_and_paths.values() for path in paths]
    # (reason, folder, whether the output, input and temp folders are exempt from it)
    rules = [(KEYS, sealed_keys.key_directory(), False), (MODELS, folder_paths.models_dir, False),
             *((MODELS, path, False) for path in registered), (USER, folder_paths.get_user_directory(), True),
             (INSTALL, folder_paths.base_path, True), *((SYSTEM, path, True) for path in _system_folders())]
    rules = [(reason, os.path.realpath(folder), exempt) for reason, folder, exempt in rules]
    # ComfyUI keeps folders for the models it saves inside the output folder, which does not make that folder hold models
    held = [(reason, folder) for reason, folder, _ in rules
            if not (reason == MODELS and any(inside(folder, zone) for zone in zones))]

    def refusal(path):
        if os.path.dirname(path) == path:
            return ROOT
        if os.path.normcase(path) == os.path.normcase(home):
            return HOME
        in_zone = any(inside(path, zone) for zone in zones)
        # the folder itself or one it lies inside is named first, so the install says so, not the keys inside it
        for reason, folder, exempt in rules:
            if inside(path, folder) and not (exempt and in_zone):
                return reason
        for reason, folder in held:
            if inside(folder, path):
                return reason
        return None

    return refusal


def _existing_folder(text):
    """The real path of an existing folder, given in full: a short one would mean a folder of wherever the server runs."""
    if not os.path.isabs(text):
        raise ValueError(NOT_WHOLE)
    if not os.path.isdir(text):
        raise ValueError(NOT_A_FOLDER)
    return os.path.realpath(text)


def check_folder(text):
    """The real path of a folder a job may work on. A ValueError says why not."""
    path = _existing_folder(text)
    reason = _refuser()(path)
    if reason:
        raise ValueError(reason)
    return path


def browse(text):
    """The folders inside a folder, each with the reason a job could not work on it, and the same for the folder itself.
    Blank is the output folder."""
    path = _existing_folder(text if text.strip() else folder_paths.get_output_directory())
    refusal = _refuser()
    folders = []
    for name in sorted(os.listdir(path), key=str.lower):
        folder = os.path.join(path, name)
        if os.path.isdir(folder):
            folders.append({"name": name, "refused": "A link, not followed" if is_link(folder) else refusal(folder)})
    parent = os.path.dirname(path)
    return {"path": path, "parent": None if parent == path else parent, "refused": refusal(path), "folders": folders}


def overlaps(folder, other):
    """True when the two folders are the same, or one holds the other."""
    folder, other = os.path.realpath(folder), os.path.realpath(other)
    return inside(folder, other) or inside(other, folder)
