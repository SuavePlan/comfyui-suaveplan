"""The gallery: the output folder listed with the original names of its sealed files, the thumbnails and pictures it
shows, and the video and sound it plays. A sealed file is opened only as far as is asked for."""
import asyncio
import os
from io import BytesIO

import av
from aiohttp import web
from nacl.exceptions import CryptoError
from PIL import UnidentifiedImageError

import folder_paths

from . import sealed_file, sealed_keys, thumbnails
from .folder_access import inside, is_link
from .image_formats import is_sealed, read_metadata
from .key_routes import LOCKED, error

PICTURES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif",
            "svg": "image/svg+xml"}
SOUNDS = {"mp3": "audio/mpeg", "wav": "audio/wav", "flac": "audio/flac", "opus": "audio/ogg", "ogg": "audio/ogg"}
# what the gallery shows or plays, and what each is served as
SHOWN = PICTURES | thumbnails.VIDEOS | SOUNDS
WEBP = "image/webp"
NOT_FOUND = "Not found."
NO_WORKFLOW = "This file has no workflow in it."
# a picture is never kept by the browser, and an svg in one cannot run anything
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"}


class Cache(dict):
    """A dict that lets go of its oldest entries beyond a limit."""

    def __init__(self, limit):
        super().__init__()
        self.limit = limit

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        # requests run in threads, and one may have emptied or trimmed the cache since the length was looked at
        if len(self) > self.limit:
            self.pop(next(iter(self), None), None)


# what a sealed file's info says, and the thumbnails made for files with none inside; both come from the key
names = Cache(10000)
thumbs = Cache(300)


def forget():
    names.clear()
    thumbs.clear()


sealed_keys.when_locked.append(forget)


def _extension(name):
    return os.path.splitext(name)[1][1:].lower()


def _resolve(path):
    """The output folder and the real path of path in it, given with / from the output folder."""
    root = os.path.realpath(folder_paths.get_output_directory())
    real = os.path.realpath(os.path.join(root, path))
    if not inside(real, root):
        raise FileNotFoundError(NOT_FOUND)
    return root, real


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _items(folder):
    items = []
    with os.scandir(folder) as entries:
        for entry in entries:
            folder_entry = entry.is_dir()
            # links and junctions are not followed, so that nothing outside the output folder is listed
            if entry.is_symlink() or (folder_entry and is_link(entry.path)):
                continue
            stat = entry.stat()
            items.append({"name": entry.name, "label": None, "kind": "folder" if folder_entry else "file", "size": stat.st_size,
                          "mtime": stat.st_mtime, "sealed": False, "key": None, "picture": False, "media": None})
    return items


def _identity(path, item):
    """Whose key a sealed file is sealed to and the name it was saved under, read once while the file stays as it is."""
    public_key = sealed_keys.unlocked_public_key()
    stamp = (path, item["size"], item["mtime"], public_key)
    found = names.get(stamp)
    if found is None:
        try:
            head = sealed_file.read_head(path)
            state = sealed_file.key_state(head, public_key)
            found = state, sealed_keys.open_info(head).name if state == "mine" else None
        # a damaged file is listed as one that cannot be read
        except (CryptoError, ValueError):
            found = None, None
        names[stamp] = found
    return found


def _describe(item, folder, unlocked):
    if item["kind"] == "folder":
        return
    path = os.path.join(folder, item["name"])
    item["sealed"] = is_sealed(path)
    if item["sealed"] and unlocked:
        item["key"], item["label"] = _identity(path, item)
    # a file shows the name it was saved under: the one in its info, or the one on disk when that is all it has
    shown = item["label"] if item["sealed"] and item["key"] != "old" else item["name"]
    extension = _extension(shown or "")
    item["picture"] = extension in PICTURES
    item["media"] = "video" if extension in thumbnails.VIDEOS else "audio" if extension in SOUNDS else None


def listing(path, sort="date", query="", offset=0, limit=100):
    """The folder at path, with the entries from offset on that fit in limit. Folders come first. A sealed file has its
    original name only while the key is unlocked."""
    root, folder = _resolve(path)
    unlocked = sealed_keys.is_unlocked()
    items = _items(folder)
    # sorting by name and searching need every name, sorting by date only the page
    whole = sort == "name" or bool(query)
    if whole:
        for item in items:
            _describe(item, folder, unlocked)
        needle = query.lower()
        items = [item for item in items if needle in item["name"].lower() or needle in (item["label"] or "").lower()]
    if sort == "name":
        items.sort(key=lambda item: (item["kind"] != "folder", (item["label"] or item["name"]).lower()))
    else:
        items.sort(key=lambda item: (item["kind"] != "folder", -item["mtime"]))
    page = items[offset:offset + limit]
    if not whole:
        for item in page:
            _describe(item, folder, unlocked)
    relative = os.path.relpath(folder, root).replace(os.sep, "/")
    path = "" if relative == "." else relative
    return {"path": path, "parent": None if relative == "." else path.rpartition("/")[0], "unlocked": unlocked,
            "total": len(items), "entries": page}


def _shown(path):
    """The real path of a file the gallery shows, its head when it is sealed, and the name it was saved under, which says
    what it is."""
    real = _resolve(path)[1]
    head = sealed_file.read_head(real) if is_sealed(real) else None
    # the first format kept no name inside, but it was never given a hidden one
    name = os.path.basename(real) if head is None or head.version == 1 else sealed_keys.open_info(head).name
    if _extension(name) not in SHOWN:
        raise FileNotFoundError(NOT_FOUND)
    return real, head, name


def _decrypted(real, name):
    return sealed_keys.open_file(sealed_file.parse(_read(real))), SHOWN[_extension(name)]


def _shrunk(real, name):
    """A thumbnail for a sealed file with none inside, made by opening it: a picture of the first format, or a video
    sealed before videos had them."""
    stat = os.stat(real)
    # the key is in the stamp, so that nothing is found while it is locked
    stamp = (real, stat.st_size, stat.st_mtime_ns, sealed_keys.unlocked_public_key())
    small = thumbs.get(stamp)
    if small is None:
        data, kind = _decrypted(real, name)
        small = thumbnails.of_file(data, name)
        if not small:
            # a small picture is shown as it is
            if _extension(name) in PICTURES:
                return data, kind
            raise FileNotFoundError(NOT_FOUND)
        thumbs[stamp] = small
    return small, WEBP


def thumbnail(path):
    """The small picture a tile shows, with its content type: the first frame of a video, or the picture itself when it
    is small."""
    real, head, name = _shown(path)
    extension = _extension(name)
    # sound has none
    if extension in SOUNDS:
        raise FileNotFoundError(NOT_FOUND)
    if head is None:
        if extension in thumbnails.VIDEOS:
            small = thumbnails.of_video(real)
            if not small:
                raise FileNotFoundError(NOT_FOUND)
            return small, WEBP
        data = _read(real)
        small = thumbnails.of(data)
        return (small, WEBP) if small else (data, PICTURES[extension])
    if head.version == 1:
        return _shrunk(real, name)
    small = sealed_keys.open_thumbnail(head)
    if small:
        return small, WEBP
    return _decrypted(real, name) if extension in PICTURES else _shrunk(real, name)


def picture(path):
    """The picture, video or sound in full, with its content type."""
    real, head, name = _shown(path)
    if head is None:
        return _read(real), SHOWN[_extension(name)]
    return _decrypted(real, name)


def workflow(path):
    """The workflow and the prompt a file was saved with, each None when it has none."""
    real, head, name = _shown(path)
    data = _read(real) if head is None else _decrypted(real, name)[0]
    if _extension(name) in PICTURES:
        try:
            metadata = read_metadata(data)
        # an svg is no picture to Pillow, and has nothing inside
        except UnidentifiedImageError:
            metadata = {}
    else:
        with av.open(BytesIO(data)) as media:
            # opus and ogg keep their tags on the stream, and webm and mkv give theirs back in capitals
            tags = [stream.metadata for stream in media.streams] + [media.metadata]
            metadata = {key.lower(): value for held in tags for key, value in held.items()}
    return {"workflow": metadata.get("workflow"), "prompt": metadata.get("prompt")}


def delete(path):
    """Removes a file the gallery shows: nothing else is deleted through it."""
    os.remove(_shown(path)[0])


def serving(handler):
    """Answers with what handler gives or with the reason it cannot, and always so that nothing is kept or run."""
    async def answer(request):
        try:
            response = await handler(request)
        except OSError:
            response = error(NOT_FOUND, 404)
        except sealed_keys.Locked:
            response = error(LOCKED, 423)
        except sealed_file.WrongKey as e:
            response = error(str(e), 403)
        except (CryptoError, ValueError):
            response = error("That could not be opened.", 422)
        response.headers.update(HEADERS)
        return response
    return answer


@serving
async def get_listing(request):
    query = request.query
    return web.json_response(await asyncio.to_thread(listing, query.get("path", ""), query.get("sort", "date"), query.get("q", ""),
                                                     int(query.get("offset", 0)), int(query.get("limit", 100))))


@serving
async def get_thumbnail(request):
    body, content_type = await asyncio.to_thread(thumbnail, request.query.get("path", ""))
    return web.Response(body=body, content_type=content_type)


@serving
async def get_picture(request):
    body, content_type = await asyncio.to_thread(picture, request.query.get("path", ""))
    return web.Response(body=body, content_type=content_type)


@serving
async def get_workflow(request):
    found = await asyncio.to_thread(workflow, request.query.get("path", ""))
    if not (found["workflow"] or found["prompt"]):
        return error(NO_WORKFLOW, 404)
    return web.json_response(found)


@serving
async def delete_picture(request):
    await asyncio.to_thread(delete, request.query.get("path", ""))
    return web.json_response({})


def add_routes(comfy_server):
    routes = comfy_server.routes
    routes.get("/suaveplan/gallery")(get_listing)
    routes.delete("/suaveplan/gallery")(delete_picture)
    routes.get("/suaveplan/gallery/workflow")(get_workflow)
    routes.get("/suaveplan/gallery/thumb")(get_thumbnail)
    routes.get("/suaveplan/gallery/picture")(get_picture)
