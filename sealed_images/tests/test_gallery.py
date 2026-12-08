import json
import os
import tempfile
from io import BytesIO
from pathlib import Path
from unittest import mock

from nacl.public import PrivateKey
from PIL import Image

import sealed_samples
from temp_keys import TempKeysTest, link_folder
from test_key_routes import comfy_server, serve
import folder_paths
from suaveplan.sealed_images import gallery, sealed_file, sealed_keys
from suaveplan.sealed_images.image_formats import encode

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300"/>'
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"}
DAY = 1_700_000_000


def picture(size, kind="PNG"):
    data = BytesIO()
    Image.new("RGB", size, "teal").save(data, kind)
    return data.getvalue()


def get(route, **params):
    return "GET", f"/suaveplan/gallery{route}", params


def delete(**params):
    return "DELETE", "/suaveplan/gallery", params


def fetch(*requests):
    """(status, content type, body, headers) of each request, from a server with the gallery's routes."""
    server = comfy_server()
    gallery.add_routes(server)

    async def run(client):
        answers = []
        for method, url, params in requests:
            response = await client.request(method, url, params=params)
            answers.append((response.status, response.content_type, await response.read(), response.headers))
        return answers
    return serve(run, server)


def names(found):
    return [entry["name"] for entry in found["entries"]]


class GalleryTest(TempKeysTest):
    def setUp(self):
        super().setUp()
        sealed_keys.generate_keys("pw")
        sealed_keys.unlock("pw")
        self.output = self.temp / "output"
        self.output.mkdir()
        self.addCleanup(folder_paths.set_output_directory, folder_paths.get_output_directory())
        folder_paths.set_output_directory(str(self.output))
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        self.outside = Path(outside.name)

    def put(self, name, data=b"", age=0):
        """A file of the output folder, age seconds after DAY, or a folder when data is None."""
        path = self.output / name
        if data is None:
            path.mkdir(parents=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        os.utime(path, (DAY + age, DAY + age))
        return name

    def seal(self, name, plain=None, age=0, thumbnail=b"", folder=""):
        """A sealed file of the output folder, under the name that hides name. Returns that name."""
        package = sealed_file.package_name(sealed_samples.info(name).salt, name)
        return self.put(f"{folder}/{package}".lstrip("/"), sealed_samples.sealed(plain or picture((10, 10)), name, thumbnail), age)

    def test_lists_folders_first_then_files_newest_first(self):
        self.put("sub", None, age=9)
        self.put("old.png", picture((10, 10)), age=1)
        self.put("new.png", picture((10, 10)), age=3)
        middle = self.seal("middle.webp", age=2)

        found = gallery.listing("")

        self.assertEqual(names(found), ["sub", "new.png", middle, "old.png"])
        self.assertEqual({key: found[key] for key in ("path", "parent", "unlocked", "total")},
                         {"path": "", "parent": None, "unlocked": True, "total": 4})
        self.assertEqual(found["entries"][1], {"name": "new.png", "label": None, "kind": "file", "size": len(picture((10, 10))),
                                               "mtime": DAY + 3, "sealed": False, "key": None, "picture": True,
                                               "media": None})
        self.assertEqual(found["entries"][0]["kind"], "folder")

    def test_sorts_by_the_original_name_while_unlocked(self):
        packages = {name: self.seal(name) for name in ("d.png", "a.png", "b.png")}
        self.put("sub", None)
        self.put("a plain file.png", picture((10, 10)))
        # the order of the hashes on disk must not be the order of the names, or this would show nothing
        self.assertNotEqual(sorted(packages.values()), [packages[name] for name in sorted(packages)])

        unlocked = names(gallery.listing("", sort="name"))
        sealed_keys.lock()
        locked = names(gallery.listing("", sort="name"))

        self.assertEqual(unlocked, ["sub", "a plain file.png", packages["a.png"], packages["b.png"], packages["d.png"]])
        self.assertEqual(locked, ["sub", *sorted(["a plain file.png", *packages.values()], key=str.lower)])

    def test_says_whose_key_each_file_is_sealed_to_and_which_are_pictures(self):
        self.put("plain.png", picture((10, 10)))
        self.put("notes.txt", b"hi")
        self.put("old.png", sealed_samples.sealed_format1(picture((10, 10))))
        self.put("cut.png", sealed_samples.sealed(picture((10, 10)))[:60])
        foreign = sealed_file.seal_file(bytes(PrivateKey.generate().public_key), b"x", sealed_samples.info("theirs.png"))
        theirs = self.put(sealed_file.package_name(sealed_samples.info().salt, "theirs.png"), foreign)

        mine, clip = self.seal("mine.webp"), self.seal("clip.mp4")

        entries = {entry["name"]: (entry["label"], entry["sealed"], entry["key"], entry["picture"])
                   for entry in gallery.listing("")["entries"]}

        self.assertEqual(entries, {"plain.png": (None, False, None, True), "notes.txt": (None, False, None, False),
                                   "old.png": (None, True, "old", True), "cut.png": (None, True, None, False),
                                   theirs: (None, True, "other", False), mine: ("mine.webp", True, "mine", True),
                                   clip: ("clip.mp4", True, "mine", False)})

    def test_says_which_files_are_video_and_which_are_sound(self):
        videos = [self.put("a.MP4", b"x"), self.seal("b.webm"), self.seal("c.mov"), self.seal("d.mkv")]
        sounds = [self.seal(name) for name in ("e.mp3", "f.wav", "g.flac", "h.opus", "i.ogg")]
        old = self.put("old.mp4", sealed_samples.sealed_format1(b"x"))
        foreign = sealed_file.seal_file(bytes(PrivateKey.generate().public_key), b"x", sealed_samples.info("theirs.mp4"))
        others = [self.put("n.png", picture((10, 10))), self.seal("m.glb"), self.put("theirs.png", foreign)]

        unlocked = {entry["name"]: entry["media"] for entry in gallery.listing("")["entries"]}
        sealed_keys.lock()
        locked = {entry["name"]: entry["media"] for entry in gallery.listing("")["entries"]}

        self.assertEqual(unlocked, {**dict.fromkeys(videos + [old], "video"), **dict.fromkeys(sounds, "audio"),
                                    **dict.fromkeys(others)})
        # while locked only a file that is not sealed says what it is
        self.assertEqual(locked, {**dict.fromkeys(unlocked), "a.MP4": "video"})

    def test_search_and_paging(self):
        for name in ("castle.png", "Castle gate.png", "tower.png", "moat.png"):
            self.seal(name)
        self.put("castle plain.png", picture((10, 10)))
        self.put("wall.png", picture((10, 10)))

        found = gallery.listing("", sort="name", query="CASTLE")
        paged = [gallery.listing("", sort="name", offset=offset, limit=4) for offset in (0, 4, 8)]

        self.assertEqual((found["total"], [entry["label"] or entry["name"] for entry in found["entries"]]),
                         (3, ["Castle gate.png", "castle plain.png", "castle.png"]))
        self.assertEqual([(page["total"], len(page["entries"])) for page in paged], [(6, 4), (6, 2), (6, 0)])
        self.assertEqual(names(paged[0]) + names(paged[1]), names(gallery.listing("", sort="name")))

    def test_nothing_names_a_file_while_locked(self):
        original = ("castle at dusk.png", "dragon prompt words.webp")
        for name in original:
            self.seal(name)
        listed = json.dumps(gallery.listing(""))
        for name in original:
            self.assertIn(name, listed)

        sealed_keys.lock()
        found = gallery.listing("")

        self.assertEqual([(entry["label"], entry["sealed"], entry["key"], entry["picture"]) for entry in found["entries"]],
                         [(None, True, None, False)] * 2)
        for name in original:
            self.assertNotIn(name, json.dumps(found))
        self.assertEqual((found["unlocked"], gallery.listing("", query="castle")["total"]), (False, 0))

    def test_infos_are_read_for_the_page_only_by_date(self):
        for number in range(5):
            self.seal(f"{number}.png", age=number)
        self.put("plain.png", picture((10, 10)), age=-9)

        with mock.patch.object(sealed_file, "read_head", wraps=sealed_file.read_head) as read:
            gallery.listing("", limit=2)
            by_date = read.call_count
            gallery.forget()
            gallery.listing("", sort="name", limit=2)
            by_name = read.call_count - by_date
            gallery.forget()
            gallery.listing("", query="x")

        self.assertEqual((by_date, by_name, read.call_count - by_date - by_name), (2, 5, 5))

    def test_an_info_is_kept_while_the_file_stays_as_it_is(self):
        self.seal("a.png")
        with mock.patch.object(sealed_file, "read_head", wraps=sealed_file.read_head) as read:
            gallery.listing("")
            gallery.listing("")
            self.assertEqual(read.call_count, 1)
            sealed_keys.lock()
            sealed_keys.unlock("pw")
            gallery.listing("")
            self.assertEqual(read.call_count, 2)

    def test_stays_in_the_output_folder(self):
        self.put("a.png", picture((10, 10)))
        secret = self.outside / "secret.png"
        secret.write_bytes(picture((10, 10)))
        link_folder(self.outside, self.output / "escape")

        answers = fetch(get("", path=".."), get("", path=str(self.outside)), get("", path="escape"),
                        get("/thumb", path="../" + self.outside.name + "/secret.png"), get("/thumb", path=str(secret)),
                        get("/picture", path="escape/secret.png"), get("/thumb", path="a.png/.."), get("/thumb", path="nothing.png"),
                        get("", path="a.png"), get("/thumb", path="a.png"))

        self.assertEqual([status for status, *_ in answers], [404] * 9 + [200])
        self.assertEqual(names(gallery.listing("")), ["a.png"])

    def test_a_file_the_gallery_does_not_show_is_not_served(self):
        self.put("notes.txt", b"hello")
        model = self.seal("model.glb")

        answers = fetch(get("/thumb", path="notes.txt"), get("/picture", path="notes.txt"), get("/thumb", path=model),
                        get("/picture", path=model))

        self.assertEqual([status for status, *_ in answers], [404] * 4)

    def test_serves_video_and_sound_to_be_played_and_no_thumbnail_of_sound_or_of_what_is_no_video(self):
        clip, sound = b"a clip", b"a sound"
        self.put("plain.mp4", clip)
        mine = self.seal("mine.webm", clip)
        tone = self.seal("tone.wav", sound)
        self.put("old.mp3", sealed_samples.sealed_format1(sound))
        foreign = sealed_file.seal_file(bytes(PrivateKey.generate().public_key), clip, sealed_samples.info("theirs.mp4"))
        self.put("theirs.png", foreign)
        paths = ("plain.mp4", mine, tone, "old.mp3", "theirs.png")

        answers = fetch(*(get("/picture", path=path) for path in paths))
        thumbs = fetch(*(get("/thumb", path=path) for path in paths[:4]))
        sealed_keys.lock()
        locked = fetch(get("/picture", path=mine), get("/picture", path="plain.mp4"))

        self.assertEqual([(status, kind) for status, kind, *_ in answers],
                         [(200, "video/mp4"), (200, "video/webm"), (200, "audio/wav"), (200, "audio/mpeg"),
                          (403, "application/json")])
        self.assertEqual([body for _, _, body, _ in answers[:4]], [clip, clip, sound, sound])
        self.assertEqual([status for status, *_ in thumbs], [404] * 4)
        self.assertEqual([status for status, *_ in locked], [423, 200])
        for answer in answers + thumbs + locked:
            self.assertEqual({name: answer[3][name] for name in HEADERS}, HEADERS)

    def test_a_video_has_the_thumbnail_of_its_first_frame(self):
        clip, stored = sealed_samples.video((512, 256)), picture((8, 8), "WEBP")
        self.put("plain.mp4", clip)
        sealed_with = self.seal("with.mp4", clip, thumbnail=stored)
        # as the folder job sealed videos before they had thumbnails
        without = self.seal("without.mp4", clip)
        self.put("old.mp4", sealed_samples.sealed_format1(clip))
        paths = ("plain.mp4", sealed_with, without, "old.mp4")

        with mock.patch.object(sealed_keys, "open_file", wraps=sealed_keys.open_file) as opens:
            answers = fetch(*(get("/thumb", path=path) for path in paths))
            first = opens.call_count
            again = fetch(*(get("/thumb", path=path) for path in paths))
        sealed_keys.lock()
        locked = fetch(*(get("/thumb", path=path) for path in paths))

        self.assertEqual([(status, kind) for status, kind, *_ in answers], [(200, "image/webp")] * 4)
        self.assertEqual(answers[1][2], stored)
        for number in (0, 2, 3):
            self.assertEqual(Image.open(BytesIO(answers[number][2])).size, (256, 128), paths[number])
        # only the two with none inside are opened, and once
        self.assertEqual((first, opens.call_count), (2, 2))
        self.assertEqual([body for _, _, body, _ in again], [body for _, _, body, _ in answers])
        self.assertEqual([status for status, *_ in locked], [200, 423, 423, 423])

    def test_thumbnails(self):
        big, small, mine = picture((600, 400)), picture((100, 80)), picture((8, 8), "WEBP")
        self.put("big.png", big)
        self.put("small.jpg", picture((100, 80), "JPEG"))
        self.put("drawing.svg", SVG)
        sealed_with = self.seal("with.png", big, thumbnail=mine)
        sealed_small = self.seal("small.png", small)
        self.put("old.png", sealed_samples.sealed_format1(big))
        foreign = sealed_file.seal_file(bytes(PrivateKey.generate().public_key), big, sealed_samples.info("theirs.png"))
        self.put("theirs.png", foreign)

        answers = dict(zip(("big", "small", "svg", "with", "sealed small", "format 1", "theirs"), fetch(*(
            get("/thumb", path=path) for path in ("big.png", "small.jpg", "drawing.svg", sealed_with, sealed_small, "old.png",
                                                  "theirs.png")))))

        self.assertEqual({name: answer[:2] for name, answer in answers.items()}, {
            "big": (200, "image/webp"), "small": (200, "image/jpeg"), "svg": (200, "image/svg+xml"),
            "with": (200, "image/webp"), "sealed small": (200, "image/png"), "format 1": (200, "image/webp"),
            "theirs": (403, "application/json")})
        for name in ("big", "format 1"):
            self.assertEqual(max(Image.open(BytesIO(answers[name][2])).size), 256)
        self.assertEqual(answers["small"][2], (self.output / "small.jpg").read_bytes())
        self.assertEqual(answers["svg"][2], SVG)
        self.assertEqual(answers["with"][2], mine)
        self.assertEqual(answers["sealed small"][2], small)
        self.assertIn("another key", json.loads(answers["theirs"][2])["error"])
        for answer in answers.values():
            self.assertEqual({name: answer[3][name] for name in HEADERS}, HEADERS)

    def test_a_sealed_thumbnail_is_not_served_while_locked(self):
        self.put("old.png", sealed_samples.sealed_format1(picture((600, 400))))
        sealed = self.seal("with.png", picture((600, 400)), thumbnail=picture((8, 8), "WEBP"))
        self.put("big.png", picture((600, 400)))
        self.assertEqual(fetch(get("/thumb", path="old.png"))[0][0], 200)
        self.assertTrue(gallery.thumbs)

        # as if a request were still putting its thumbnail away while the key locked
        with mock.patch.object(sealed_keys, "when_locked", []):
            sealed_keys.lock()
        self.assertTrue(gallery.thumbs)
        answers = fetch(get("/thumb", path="old.png"), get("/thumb", path=sealed), get("/picture", path=sealed),
                        get("/thumb", path="big.png"))

        self.assertEqual([status for status, *_ in answers], [423, 423, 423, 200])
        for answer in answers:
            self.assertEqual({name: answer[3][name] for name in HEADERS}, HEADERS)

    def test_pictures(self):
        big = picture((600, 400))
        self.put("big.png", big)
        self.put("drawing.svg", SVG)
        mine = self.seal("mine.jpg", big)
        self.put("old.webp", sealed_samples.sealed_format1(big))
        foreign = sealed_file.seal_file(bytes(PrivateKey.generate().public_key), big, sealed_samples.info("theirs.png"))
        self.put("theirs.png", foreign)

        answers = fetch(*(get("/picture", path=path) for path in ("big.png", "drawing.svg", mine, "old.webp", "theirs.png")))

        self.assertEqual([(status, kind) for status, kind, *_ in answers],
                         [(200, "image/png"), (200, "image/svg+xml"), (200, "image/jpeg"), (200, "image/webp"),
                          (403, "application/json")])
        self.assertEqual([body for _, _, body, _ in answers[:4]], [big, SVG, big, big])
        for answer in answers:
            self.assertEqual({name: answer[3][name] for name in HEADERS}, HEADERS)

    def test_gives_the_workflow_inside_a_picture(self):
        inside = {"workflow": '{"id": 7}', "prompt": '{"1": 2}'}
        pngs, jpgs, webps = ({"format": "png", "compress_level": 4}, {"format": "jpg", "quality": 95, "progressive": False},
                             {"format": "webp", "lossless": True, "quality": 80, "method": 4})
        image = Image.new("RGB", (8, 8))
        self.put("plain.png", encode(image, pngs, inside))
        self.put("plain.webp", encode(image, webps, {"workflow": inside["workflow"]}))
        self.put("blank.png", picture((8, 8)))
        self.put("drawing.svg", SVG)
        self.put("old.png", sealed_samples.sealed_format1(encode(image, pngs, inside)))
        sealed = self.seal("sealed.jpg", encode(image, jpgs, inside))
        foreign = sealed_file.seal_file(bytes(PrivateKey.generate().public_key), encode(image, pngs, inside),
                                        sealed_samples.info("theirs.png"))
        self.put("theirs.png", foreign)

        answers = fetch(*(get("/workflow", path=path) for path in ("plain.png", "plain.webp", sealed, "old.png", "blank.png",
                                                                   "drawing.svg", "theirs.png")))
        sealed_keys.lock()
        locked = fetch(get("/workflow", path=sealed), get("/workflow", path="plain.png"))

        self.assertEqual([status for status, *_ in answers], [200, 200, 200, 200, 404, 404, 403])
        self.assertEqual([json.loads(body) for _, _, body, _ in answers[:4]],
                         [inside, {"workflow": inside["workflow"], "prompt": None}, inside, inside])
        self.assertEqual(json.loads(answers[4][2])["error"], "This file has no workflow in it.")
        self.assertEqual(json.loads(answers[5][2])["error"], "This file has no workflow in it.")
        self.assertEqual([status for status, *_ in locked], [423, 200])
        for answer in answers + locked:
            self.assertEqual({name: answer[3][name] for name in HEADERS}, HEADERS)

    def test_gives_the_workflow_inside_video_and_sound(self):
        inside = {"workflow": '{"id": 7}', "prompt": '{"1": 2}'}
        self.put("plain.mp4", sealed_samples.video(metadata=inside))
        webm = self.seal("mine.webm", sealed_samples.video(container="webm", metadata=inside))
        mkv = self.seal("mine.mkv", sealed_samples.video(container="matroska", metadata=inside))
        mov = self.seal("mine.mov", sealed_samples.video(container="mov", metadata=inside))
        self.put("plain.flac", sealed_samples.sound(metadata=inside))
        mp3 = self.seal("mine.mp3", sealed_samples.sound("mp3", inside))
        opus = self.seal("mine.opus", sealed_samples.sound("opus", inside))
        self.put("blank.mp4", sealed_samples.video())
        self.put("blank.flac", sealed_samples.sound())
        self.put("broken.mp4", b"not a video")
        paths = ("plain.mp4", webm, mkv, mov, "plain.flac", mp3, opus, "blank.mp4", "blank.flac", "broken.mp4")

        answers = fetch(*(get("/workflow", path=path) for path in paths))
        sealed_keys.lock()
        locked = fetch(get("/workflow", path=webm), get("/workflow", path="plain.mp4"))

        self.assertEqual([status for status, *_ in answers], [200] * 7 + [404, 404, 422])
        self.assertEqual([json.loads(body) for _, _, body, _ in answers[:7]], [inside] * 7)
        self.assertEqual([status for status, *_ in locked], [423, 200])

    def test_deletes_what_it_shows_and_nothing_else(self):
        self.put("a.png", picture((10, 10)))
        self.put("b.png", picture((10, 10)))
        self.put("notes.txt", b"hello")
        self.put("folder.png/c.png", picture((10, 10)))
        (self.outside / "secret.png").write_bytes(picture((10, 10)))
        link_folder(self.outside, self.output / "escape")
        mine, clip, late = self.seal("mine.webp"), self.seal("clip.mp4"), self.seal("late.png")
        model = self.seal("model.glb")
        foreign = sealed_file.seal_file(bytes(PrivateKey.generate().public_key), b"x", sealed_samples.info("theirs.png"))
        self.put("theirs.png", foreign)

        answers = fetch(delete(path="a.png"), delete(path=mine), delete(path="a.png"), delete(path="notes.txt"),
                        delete(path=model), delete(path="folder.png"), delete(path="theirs.png"), delete(path="escape/secret.png"),
                        delete(path="../" + self.outside.name + "/secret.png"), delete(path=""))
        answers += fetch(delete(path=clip))
        sealed_keys.lock()
        locked = fetch(delete(path=late), delete(path="b.png"))

        self.assertEqual([status for status, *_ in answers], [200, 200, 404, 404, 404, 404, 403, 404, 404, 404, 200])
        self.assertEqual([status for status, *_ in locked], [423, 200])
        self.assertEqual(json.loads(answers[0][2]), {})
        self.assertFalse(any((self.output / name).exists() for name in ("a.png", mine, "b.png", clip)))
        self.assertTrue(all((self.output / name).exists() for name in ("notes.txt", "folder.png/c.png", "theirs.png", model, late)))
        self.assertTrue((self.outside / "secret.png").exists())
        for answer in answers + locked:
            self.assertEqual({name: answer[3][name] for name in HEADERS}, HEADERS)

    def test_a_listing_is_served_with_the_same_headers(self):
        self.seal("a.png")

        [(status, kind, body, headers), (_, _, found, _)] = fetch(get("", sort="name", limit="5", q="A.PN"), get("", q="zzz"))

        self.assertEqual((status, kind, json.loads(body)["total"], json.loads(found)["total"]), (200, "application/json", 1, 0))
        self.assertEqual({name: headers[name] for name in HEADERS}, HEADERS)

    def test_listing_a_subfolder(self):
        self.put("one/two/a.png", picture((10, 10)))

        found = gallery.listing("one/two")

        self.assertEqual((found["path"], found["parent"], names(found)), ("one/two", "one", ["a.png"]))
        self.assertEqual(gallery.listing("one")["parent"], "")

    def test_locking_empties_the_caches(self):
        self.seal("a.png")
        self.put("old.png", sealed_samples.sealed_format1(picture((600, 400))))
        sealed_keys.set_lock_after("5")

        def fill():
            gallery.listing("")
            gallery.thumbnail("old.png")
            self.assertTrue(gallery.names and gallery.thumbs)

        fill()
        sealed_keys.lock()
        self.assertEqual((len(gallery.names), len(gallery.thumbs)), (0, 0))

        sealed_keys.unlock("pw")
        fill()
        sealed_keys.unlocked_at -= 301
        self.assertFalse(sealed_keys.is_unlocked())
        self.assertEqual((len(gallery.names), len(gallery.thumbs)), (0, 0))

    def test_the_caches_are_bounded(self):
        self.assertEqual((gallery.names.limit, gallery.thumbs.limit), (10000, 300))
        for cache in (gallery.names, gallery.thumbs):
            for number in range(cache.limit + 5):
                cache[number] = number
            self.assertEqual(len(cache), cache.limit)
            self.assertNotIn(0, cache)
            self.assertIn(cache.limit + 4, cache)
