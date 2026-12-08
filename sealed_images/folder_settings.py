"""What the folder job works on: the file types, the size limit, and whether encrypted files are renamed."""
import json
import re

from . import sealed_keys

SETTINGS = "folder_settings.json"
DEFAULT_TYPES = "png,jpg,jpeg,webp,gif,svg,mp4,mov,webm,mkv,mp3,wav,flac,opus,ogg,glb"
DEFAULT_MAX_MB = 500
# never encrypted by a folder job, whatever the list says: models, code and configuration, keys and databases
NEVER = frozenset("safetensors ckpt pt pth bin gguf onnx py pyc js json yaml yml toml ini cfg bat cmd ps1 sh exe dll "
                  "key db sqlite".split())


def clean_types(text):
    """The comma-separated extensions as a list: lower case, without dots or spaces, each once."""
    types = []
    for entry in text.split(","):
        name = re.sub(r"[.\s]", "", entry.lower())
        if not name:
            continue
        if not re.fullmatch(r"[a-z0-9]+", name):
            raise ValueError(f"\"{entry.strip()}\" is not a file type: use letters and digits only, like png.")
        if name in NEVER:
            raise ValueError(f"{name} files are never encrypted by a folder job: models, code, configuration, keys "
                             "and databases are left alone.")
        if name not in types:
            types.append(name)
    if not types:
        raise ValueError("Give at least one file type, like png.")
    return types


def _stored():
    path = sealed_keys.key_directory() / SETTINGS
    stored = json.loads(path.read_text()) if path.is_file() else {}
    return {"types": DEFAULT_TYPES.split(","), "max_mb": DEFAULT_MAX_MB, "hide_names": True, **stored}


def get_settings():
    """The saved settings. The types are checked again, in case the file was edited by hand."""
    settings = _stored()
    return {**settings, "types": clean_types(",".join(settings["types"]))}


def set_settings(types=None, max_mb=None, hide_names=None):
    """Saves what is given, keeps the rest, and answers with the settings."""
    settings = _stored()
    if types is not None:
        settings["types"] = clean_types(types)
    if max_mb is not None:
        if not isinstance(max_mb, int) or max_mb < 1:
            raise ValueError("The size limit is a whole number of MB, 1 or more.")
        settings["max_mb"] = max_mb
    if hide_names is not None:
        settings["hide_names"] = bool(hide_names)
    sealed_keys.key_directory().mkdir(parents=True, exist_ok=True)
    sealed_keys.write_whole(sealed_keys.key_directory() / SETTINGS, json.dumps(settings).encode())
    return settings
