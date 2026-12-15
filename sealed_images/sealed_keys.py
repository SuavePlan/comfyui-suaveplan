"""The sealed box key pair: the public key in the clear, the private key locked by a password."""
import base64
import os
import time
from pathlib import Path

from nacl import pwhash, secret, utils
from nacl.public import PrivateKey

import folder_paths

from . import sealed_file

PUBLIC_KEY = "public.key"
PRIVATE_KEY = "private.key"
# the public key of the stored private key, in the clear so that it is known while that is locked
OWN_KEY = "private.key.pub"
LOCK_AFTER = "lock_after"
# minutes from the unlocking, "tabs" for when the last ComfyUI tab closes, or "restart"
LOCK_CHOICES = ("5", "15", "30", "60", "120", "180", "tabs", "restart")

# the opened private key, held in memory only
unlocked = None
unlocked_at = 0.0
# what whatever keeps something that came from the opened key needs to call, with no arguments, to drop it when the key locks
when_locked = []


class Locked(RuntimeError):
    pass


def key_directory():
    # a "__" user folder is never served over HTTP
    return Path(folder_paths.get_system_user_directory("suaveplan"))


def write_whole(path, data, times=None):
    """Replace path with data so that it never holds half a file. times keeps a file's (access, modification) ns."""
    temporary = f"{path}.suaveplan-part"
    try:
        with open(temporary, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if times:
            os.utime(temporary, ns=times)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)


def _write(name, text):
    key_directory().mkdir(parents=True, exist_ok=True)
    write_whole(key_directory() / name, text.encode())


def _read_key(name):
    path = key_directory() / name
    if not path.is_file():
        raise FileNotFoundError(f"No SuavePlan key at {path}. Add one with the key button in ComfyUI's top bar.")
    return base64.b64decode(path.read_text())


def public_key_bytes():
    """The stored public key."""
    return _read_key(PUBLIC_KEY)


def _b64(key):
    return base64.b64encode(bytes(key)).decode()


def _key_bytes(text, kind):
    """The 32 bytes of a base64 key as pasted, line breaks and all."""
    try:
        key = base64.b64decode("".join(text.split()), validate=True)
    except ValueError:
        key = b""
    if len(key) != PrivateKey.SIZE:
        raise ValueError(f"That is not a {kind} key: it should be 32 bytes in base64.")
    return key


def _password_box(password, salt):
    key = pwhash.argon2id.kdf(secret.SecretBox.KEY_SIZE, password.encode(), salt,
                              opslimit=pwhash.argon2id.OPSLIMIT_MODERATE, memlimit=pwhash.argon2id.MEMLIMIT_MODERATE)
    return secret.SecretBox(key)


def private_key(password):
    """The stored private key, opened with its password."""
    data = _read_key(PRIVATE_KEY)
    salt, locked = data[:pwhash.argon2id.SALTBYTES], data[pwhash.argon2id.SALTBYTES:]
    return PrivateKey(_password_box(password, salt).decrypt(locked))


def _require_password(password):
    """The stored private key, so that only someone who knows its password changes the keys; None without one."""
    return private_key(password) if has_private_key() else None


def public_key():
    """The stored public key in base64, or an empty string."""
    path = key_directory() / PUBLIC_KEY
    return path.read_text().strip() if path.is_file() else ""


def has_private_key():
    return (key_directory() / PRIVATE_KEY).is_file()


def own_public_key():
    """The public key of the stored private key in base64. Empty without one, and for one that was stored before this
    was noted and has not been unlocked since."""
    path = key_directory() / OWN_KEY
    return path.read_text() if has_private_key() and path.is_file() else ""


def has_public_key():
    return (key_directory() / PUBLIC_KEY).is_file()


def save_keys(public_text="", private_text="", new_password="", password=""):
    """Store what was typed: a public key, a private key to import, a new password. Returns a warning or ""."""
    old = _require_password(password)
    public_text = "".join(public_text.split())
    key = old
    if private_text.strip():
        if not new_password:
            raise ValueError("Type a new password to lock the private key with.")
        key = PrivateKey(_key_bytes(private_text, "private"))
        # still showing the old public key means it was not typed over
        if public_text == public_key():
            public_text = ""
    if new_password and key is None:
        raise ValueError("There is no private key for that password to lock.")
    if not public_text and key is not None:
        public_text = _b64(key.public_key)
    if public_text:
        _key_bytes(public_text, "public")

    if new_password:
        salt = utils.random(pwhash.argon2id.SALTBYTES)
        _write(PRIVATE_KEY, base64.b64encode(salt + _password_box(new_password, salt).encrypt(bytes(key))).decode())
        _write(OWN_KEY, _b64(key.public_key))
    if private_text.strip():
        lock()
    if public_text:
        _write(PUBLIC_KEY, public_text)
    if public_text and key is not None and public_text != _b64(key.public_key):
        return "That public key does not belong to your private key, so this ComfyUI cannot open what it encrypts."
    return ""


def generate_keys(new_password, password=""):
    """Store a new pair. Returns the private key in base64, to be backed up."""
    private_text = _b64(PrivateKey.generate())
    save_keys(private_text=private_text, new_password=new_password, password=password)
    return private_text


def clear_key(name, password=""):
    _require_password(password)
    (key_directory() / {"public": PUBLIC_KEY, "private": PRIVATE_KEY}[name]).unlink(missing_ok=True)
    if name == "private":
        lock()


def lock_after():
    path = key_directory() / LOCK_AFTER
    return path.read_text() if path.is_file() else "restart"


def set_lock_after(value):
    if value not in LOCK_CHOICES:
        raise ValueError(f"Not a lock time: {value}")
    _write(LOCK_AFTER, value)


def unlock(password):
    global unlocked, unlocked_at
    unlocked = private_key(password)
    unlocked_at = time.monotonic()
    _write(OWN_KEY, _b64(unlocked.public_key))


def lock():
    global unlocked
    unlocked = None
    for forget in when_locked:
        forget()


def is_unlocked():
    after = lock_after()
    if unlocked is not None and after.isdigit() and time.monotonic() - unlocked_at >= int(after) * 60:
        lock()
    return unlocked is not None


def unlocked_key():
    if not is_unlocked():
        raise Locked("The SuavePlan private key is locked. Press \"Unlock key\" on SuavePlan Load Image.")
    return unlocked


def unlocked_public_key():
    """The public key of the unlocked private key, which says whose files are whose."""
    return bytes(unlocked_key().public_key)


def open_file(sealed):
    """The picture in a sealed file, as parsed by sealed_file.parse."""
    return sealed_file.open_image(sealed, unlocked_key())


def open_info(sealed):
    return sealed_file.open_info(sealed, unlocked_key())


def open_thumbnail(sealed):
    return sealed_file.open_thumbnail(sealed, unlocked_key())
