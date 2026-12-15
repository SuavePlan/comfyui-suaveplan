import asyncio
import base64
import os
import threading
import time
from io import BytesIO

from aiohttp import web
from nacl.exceptions import CryptoError
from PIL import Image

import folder_paths

from . import folder_settings, sealed_file, sealed_keys
from .folder_access import browse, check_folder, overlaps
from .folder_sealing import change_files, scan
from .image_formats import is_sealed, read_metadata

LOCKED = "The SuavePlan private key is locked."
MB = 1024 * 1024

# seconds without a ComfyUI tab before "all tabs closed" locks; a reload reconnects well within them
TABS_GRACE = 15

# ComfyUI's server, for its open tabs and its queue
server = None
watcher = None
# the folder being encrypted or decrypted, or the last one that was
folder_job = {"action": None, "total": 0, "done": 0, "failed": [], "running": False, "cancel": False, "cancelled": False,
              "skipped": []}


def error(message, status=400):
    return web.json_response({"error": message}, status=status)


def refusing(handler):
    """Answers with the reason when keys or files cannot be changed."""
    async def answer(request):
        try:
            return await handler(request)
        except CryptoError:
            return error("Wrong password.", 403)
        except FileNotFoundError as e:
            return error(str(e), 404)
        except (OSError, ValueError) as e:
            return error(str(e))
    return answer


def key_state(**more):
    return web.json_response({
        "keys": sealed_keys.has_private_key(),
        "unlocked": sealed_keys.is_unlocked(),
        "encryption": sealed_keys.has_public_key(),
        "public_key": sealed_keys.public_key(),
        "lock_after": sealed_keys.lock_after(),
        **more,
    })


async def lock_when_tabs_close():
    """While unlocked for "all tabs closed", lock once there has been no tab for TABS_GRACE seconds."""
    seen = time.monotonic()
    while sealed_keys.is_unlocked():
        await asyncio.sleep(TABS_GRACE / 15)
        if server.sockets or sealed_keys.lock_after() != "tabs":
            seen = time.monotonic()
        elif time.monotonic() - seen >= TABS_GRACE:
            sealed_keys.lock()


async def get_key(request):
    return key_state()


@refusing
async def unlock(request):
    global watcher
    password = (await request.json())["password"]
    # opening the key takes about a second, so it runs off the server's event loop
    await asyncio.to_thread(sealed_keys.unlock, password)
    if watcher:
        watcher.cancel()
    watcher = asyncio.create_task(lock_when_tabs_close())
    return key_state()


async def lock(request):
    sealed_keys.lock()
    return key_state()


@refusing
async def save_keys(request):
    typed = await request.json()
    warning = await asyncio.to_thread(sealed_keys.save_keys, typed["public_key"], typed["private_key"],
                                      typed["new_password"], typed["password"])
    return key_state(warning=warning)


@refusing
async def generate_keys(request):
    typed = await request.json()
    private_key = await asyncio.to_thread(sealed_keys.generate_keys, typed["new_password"], typed["password"])
    # the one time a private key is sent to the page: to be backed up
    return key_state(private_key=private_key)


@refusing
async def clear_key(request):
    typed = await request.json()
    await asyncio.to_thread(sealed_keys.clear_key, typed["key"], typed["password"])
    return key_state()


@refusing
async def lock_after(request):
    sealed_keys.set_lock_after((await request.json())["lock_after"])
    return key_state()


@refusing
async def folder_state(request):
    """The progress of the folder job and, with ?action=, what that action would change in ?folder=."""
    answer = dict(folder_job)
    action = request.query.get("action")
    if action:
        unlocked = sealed_keys.is_unlocked()
        # what would be encrypted is counted without the key, but saying whose a sealed file is takes it
        if not unlocked and action != "encrypt":
            return error(LOCKED, 423)
        folder = check_folder(request.query.get("folder") or folder_paths.get_output_directory())
        settings = folder_settings.get_settings()
        found = await asyncio.to_thread(scan, folder, action, settings["types"], request.query.get("subfolders") != "0",
                                        settings["max_mb"] * MB, sealed_keys.unlocked_public_key() if unlocked else None)
        # while locked no file is named to whoever can reach the server
        samples = [os.path.relpath(path, folder).replace(os.sep, "/") for path in found["paths"][:3 if unlocked else 0]]
        # only Encrypt has a size limit: what Decrypt skips is counted in other_key
        answer["found"] = {"folder": folder, "count": len(found["paths"]), "bytes": found["bytes"], "extensions": found["extensions"],
                           "over_limit": len(found["skipped"]) if action == "encrypt" else 0,
                           "other_key": found["keys"]["other"], "old_format": found["keys"]["old"], "samples": samples}
    return web.json_response(answer)


@refusing
async def change_folder(request):
    typed = await request.json()
    action = typed["action"]
    if action == "decrypt":
        # what is decrypted is left readable, so it takes the password even with the key unlocked
        key = await asyncio.to_thread(sealed_keys.private_key, typed["password"])
    elif sealed_keys.is_unlocked():
        key = sealed_keys.unlocked_key()
    elif action == "encrypt":
        # the public key does the encrypting, so this needs no password
        key = None
        if sealed_keys.has_private_key() and not sealed_keys.own_public_key():
            return error("Unlock the key once, so that SuavePlan can check your public key goes with it. "
                         "After that, encrypting needs no password.", 423)
    else:
        return error(LOCKED, 423)
    # of the private key, from the key itself or from the note of it. Without one here, it is kept somewhere else.
    own = base64.b64encode(bytes(key.public_key)).decode() if key else sealed_keys.own_public_key()
    if action != "decrypt" and own and sealed_keys.public_key() != own:
        return error("Encrypting and upgrading need the public key that belongs to your private key. Press Set public key "
                     "with its box empty to fill it in.")
    public_key = bytes(key.public_key) if key else sealed_keys.public_key_bytes()
    folder = check_folder(typed.get("folder") or folder_paths.get_output_directory())
    settings = folder_settings.get_settings()
    if folder_job["running"]:
        return error("Wait for the folder job to finish first.", 409)
    if server.prompt_queue.get_tasks_remaining() and any(
            overlaps(folder, other) for other in (folder_paths.get_output_directory(), folder_paths.get_input_directory())):
        return error("Wait for the queue to finish first: it uses this folder.", 409)
    # scanned here, not off the event loop, so that no second start can come in before the job is claimed
    found = scan(folder, action, settings["types"], typed.get("subfolders", True), settings["max_mb"] * MB, public_key)
    folder_job.update(action=action, total=len(found["paths"]), done=0, failed=[], running=True, cancel=False, cancelled=False,
                      skipped=[f"{name}: {reason}" for name, reason in found["skipped"]])
    threading.Thread(target=change_files, args=(folder, found["paths"], action, key, settings["hide_names"], folder_job),
                     daemon=True).start()
    return web.json_response(folder_job)


async def cancel_folder(request):
    if folder_job["running"]:
        folder_job["cancel"] = True
    return web.json_response(dict(folder_job))


@refusing
async def browse_folders(request):
    if not sealed_keys.is_unlocked():
        return error(LOCKED, 423)
    return web.json_response(await asyncio.to_thread(browse, request.query.get("path", "")))


@refusing
async def get_folder_settings(request):
    return web.json_response({**folder_settings.get_settings(), "default_types": folder_settings.DEFAULT_TYPES})


@refusing
async def set_folder_settings(request):
    typed = await request.json()
    return web.json_response(folder_settings.set_settings(typed.get("types"), typed.get("max_mb"), typed.get("hide_names")))


async def workflow(request):
    """The workflow inside a sealed picture, for restoring the nodes. The picture itself is not sent back."""
    sealed = await request.read()
    if not sealed_keys.is_unlocked():
        return error(LOCKED, 423)
    try:
        metadata = read_metadata(sealed_keys.open_file(sealed_file.parse(sealed)))
    except sealed_file.WrongKey as e:
        return error(str(e))
    except (CryptoError, OSError, ValueError):
        return error("Not encrypted to your key, damaged, or not a picture.")
    if not metadata.get("workflow") and not metadata.get("prompt"):
        return error("This picture has no workflow in it.")
    return web.json_response({"workflow": metadata.get("workflow"), "prompt": metadata.get("prompt")})


@refusing
async def picture(request):
    """What SuavePlan Load Image shows in its box: an encrypted picture decrypted if it can be, else the file."""
    name = (await request.json())["image"]
    if not folder_paths.exists_annotated_filepath(name):
        return error("No such picture.", 404)
    path = folder_paths.get_annotated_filepath(name)
    with open(path, "rb") as f:
        data = f.read()
    sealed = is_sealed(path)
    if sealed and sealed_keys.is_unlocked():
        try:
            opened = sealed_keys.open_file(sealed_file.parse(data))
            Image.open(BytesIO(opened))
            data = opened
        # sealed to another key, damaged or not a picture: the box shows the noise
        except (CryptoError, OSError, ValueError):
            pass
    # the type is taken from the bytes, so that only a picture is ever served, and as what it is
    return web.Response(body=data, content_type=Image.open(BytesIO(data)).get_format_mimetype(),
                        headers={"Cache-Control": "no-store", "Suaveplan-Sealed": str(int(sealed))})


def add_routes(comfy_server):
    global server
    server = comfy_server
    routes = server.routes
    routes.get("/suaveplan/key")(get_key)
    routes.post("/suaveplan/unlock")(unlock)
    routes.post("/suaveplan/lock")(lock)
    routes.post("/suaveplan/keys")(save_keys)
    routes.post("/suaveplan/keys/generate")(generate_keys)
    routes.post("/suaveplan/keys/clear")(clear_key)
    routes.post("/suaveplan/lock_after")(lock_after)
    routes.get("/suaveplan/folder")(folder_state)
    routes.post("/suaveplan/folder")(change_folder)
    routes.post("/suaveplan/folder/cancel")(cancel_folder)
    routes.get("/suaveplan/folder/browse")(browse_folders)
    routes.get("/suaveplan/folder/settings")(get_folder_settings)
    routes.post("/suaveplan/folder/settings")(set_folder_settings)
    routes.post("/suaveplan/workflow")(workflow)
    routes.post("/suaveplan/picture")(picture)
