import asyncio
import base64
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from nacl.public import PrivateKey, SealedBox
from PIL import Image

import sealed_samples
from temp_keys import TempKeysTest
import folder_paths
from suaveplan.sealed_images import folder_access, folder_sealing, folder_settings, key_routes, sealed_file, sealed_keys
from suaveplan.sealed_images.image_formats import encode, is_sealed

STATE = ("GET", "/suaveplan/key", None)
LOCK = ("POST", "/suaveplan/lock", None)


def unlock(password):
    return ("POST", "/suaveplan/unlock", {"password": password})


def restore(sealed):
    return ("POST", "/suaveplan/workflow", sealed)


def generate(new_password, password=""):
    return ("POST", "/suaveplan/keys/generate", {"new_password": new_password, "password": password})


def save(public_key="", private_key="", new_password="", password=""):
    return ("POST", "/suaveplan/keys", {"public_key": public_key, "private_key": private_key,
                                        "new_password": new_password, "password": password})


def clear(key, password=""):
    return ("POST", "/suaveplan/keys/clear", {"key": key, "password": password})


def lock_after(value):
    return ("POST", "/suaveplan/lock_after", {"lock_after": value})


def change_folder(action, **more):
    return ("POST", "/suaveplan/folder", {"action": action, **more})


def seal(data):
    return sealed_samples.sealed(data)


def jpg(metadata):
    return encode(Image.new("RGB", (4, 4)), {"format": "jpg", "quality": 95, "progressive": False}, metadata)


def state(keys, unlocked, encryption):
    return 200, {"keys": keys, "unlocked": unlocked, "encryption": encryption,
                 "public_key": sealed_keys.public_key(), "lock_after": "restart"}


def comfy_server(queued=0):
    return SimpleNamespace(routes=web.RouteTableDef(), sockets={},
                           prompt_queue=SimpleNamespace(get_tasks_remaining=lambda: queued))


def serve(run, server=None):
    server = server or comfy_server()

    async def main():
        key_routes.add_routes(server)
        app = web.Application()
        app.add_routes(server.routes)
        async with TestClient(TestServer(app)) as client:
            return await run(client)
    return asyncio.run(main())


def send(*requests, server=None):
    async def run(client):
        responses = [await client.request(method, path, **{"data" if isinstance(body, bytes) else "json": body})
                     for method, path, body in requests]
        return [(response.status, await response.json()) for response in responses]
    return serve(run, server)


class KeyRoutesTest(TempKeysTest):
    def test_unlock_then_lock(self):
        sealed_keys.generate_keys("pw")
        self.assertEqual(send(STATE, unlock("pw"), LOCK),
                         [state(True, False, True), state(True, True, True), state(True, False, True)])

    def test_wrong_password(self):
        sealed_keys.generate_keys("pw")
        self.assertEqual(send(unlock("nope")), [(403, {"error": "Wrong password."})])
        self.assertFalse(sealed_keys.is_unlocked())

    def test_without_keys(self):
        first, (status, body) = send(STATE, unlock("pw"))
        self.assertEqual(first, state(False, False, False))
        self.assertEqual(status, 404)
        self.assertIn("key button", body["error"])

    def test_a_public_key_alone_enables_encryption(self):
        sealed_keys.generate_keys("pw")
        (self.keys / "private.key").unlink()
        self.assertEqual(send(STATE), [state(False, False, True)])

    def test_generates_saves_and_clears_keys(self):
        [(status, generated)] = send(generate("pw"))
        self.assertEqual(status, 200)
        key = PrivateKey(base64.b64decode(generated["private_key"]))
        self.assertEqual(base64.b64decode(generated["public_key"]), bytes(key.public_key))

        other = base64.b64encode(bytes(PrivateKey.generate().public_key)).decode()
        [(status, saved)] = send(save(public_key=other, password="pw"))
        self.assertEqual((status, saved["public_key"]), (200, other))
        self.assertIn("does not belong", saved["warning"])

        [(status, cleared)] = send(clear("private", "pw"))
        self.assertEqual((status, cleared["keys"], cleared["encryption"]), (200, False, True))

    def test_the_stored_private_key_is_never_sent(self):
        [(_, generated)] = send(generate("pw"))
        answers = send(STATE, unlock("pw"), STATE, save(password="pw"), LOCK)
        self.assertNotIn(generated["private_key"], json.dumps(answers))

    def test_says_why_a_change_to_the_keys_is_refused(self):
        sealed_keys.generate_keys("pw")
        wrong = (403, {"error": "Wrong password."})
        self.assertEqual(send(generate("new"), clear("private", "nope"), save(password="nope")), [wrong] * 3)
        for request, reason in ((save(public_key="hello", password="pw"), "public key"),
                                (lock_after("7"), "lock time")):
            [(status, answer)] = send(request)
            self.assertEqual(status, 400)
            self.assertIn(reason, answer["error"])

    def test_keeps_the_lock_time(self):
        [(status, answer)] = send(lock_after("30"))
        self.assertEqual((status, answer["lock_after"], sealed_keys.lock_after()), (200, "30", "30"))

    def test_all_tabs_closed_locks_once_the_last_tab_has_gone(self):
        sealed_keys.generate_keys("pw")
        sealed_keys.set_lock_after("tabs")
        server = comfy_server()
        server.sockets["tab"] = None

        async def run(client):
            await client.post("/suaveplan/unlock", json={"password": "pw"})
            await asyncio.sleep(0.6)
            seen = [sealed_keys.is_unlocked()]
            # a reload is gone for a moment only
            server.sockets.clear()
            await asyncio.sleep(0.1)
            server.sockets["tab"] = None
            await asyncio.sleep(0.5)
            seen.append(sealed_keys.is_unlocked())
            server.sockets.clear()
            await asyncio.sleep(0.8)
            return seen + [sealed_keys.is_unlocked()]

        with mock.patch.object(key_routes, "TABS_GRACE", 0.3):
            self.assertEqual(serve(run, server), [True, True, False])

    def test_other_lock_times_do_not_watch_the_tabs(self):
        sealed_keys.generate_keys("pw")

        async def run(client):
            await client.post("/suaveplan/unlock", json={"password": "pw"})
            await asyncio.sleep(0.8)
            return sealed_keys.is_unlocked()

        with mock.patch.object(key_routes, "TABS_GRACE", 0.3):
            self.assertTrue(serve(run))

    def test_returns_the_workflow_and_never_the_picture(self):
        sealed_keys.generate_keys("pw")
        sealed = seal(jpg({"workflow": '{"id": 7}', "prompt": '{"1": 2}'}))
        self.assertEqual(send(restore(sealed))[0][0], 423)

        sealed_keys.unlock("pw")

        self.assertEqual(send(restore(sealed)), [(200, {"workflow": '{"id": 7}', "prompt": '{"1": 2}'})])

    def test_reads_a_file_of_either_format(self):
        sealed_keys.generate_keys("pw")
        sealed_keys.unlock("pw")
        picture = jpg({"workflow": '{"id": 7}'})
        for data in (sealed_samples.sealed(picture), sealed_samples.sealed_format1(picture)):
            self.assertEqual(send(restore(data)), [(200, {"workflow": '{"id": 7}', "prompt": None})])

    def test_a_file_of_another_key_says_so(self):
        sealed_keys.generate_keys("pw")
        sealed_keys.unlock("pw")
        other = sealed_file.seal_file(bytes(PrivateKey.generate().public_key), jpg({"workflow": "{}"}), sealed_samples.info())

        [(status, answer)] = send(restore(other))

        self.assertEqual(status, 400)
        self.assertIn("another key", answer["error"])

    def test_files_there_is_no_workflow_to_get_from(self):
        sealed_keys.generate_keys("pw")
        sealed_keys.unlock("pw")
        # not a picture, cut off ones, an ordinary one, two that do not decrypt, two without a workflow inside
        for body in (b"junk", seal(jpg({}))[:45], seal(jpg({}))[:60], jpg({}), sealed_samples.format1(b"x" * 100),
                     sealed_samples.format1(b"x"), seal(b"not a picture"), seal(jpg({}))):
            [(status, answer)] = send(restore(body))
            self.assertEqual(status, 400, body[:20])
            self.assertTrue(answer["error"])


class FolderRoutesTest(TempKeysTest):
    def setUp(self):
        super().setUp()
        sealed_keys.generate_keys("pw")
        sealed_keys.unlock("pw")
        self.output = self.temp / "output"
        self.output.mkdir()
        (self.output / "a.png").write_bytes(b"hello")
        self.addCleanup(folder_paths.set_output_directory, folder_paths.get_output_directory())
        folder_paths.set_output_directory(str(self.output))
        # self.temp is the user folder, which a job refuses, so another folder lives in a second one
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        self.pics = Path(outside.name) / "pics"
        (self.pics / "sub").mkdir(parents=True)

    def wait_for_the_job(self):
        while key_routes.folder_job["running"]:
            time.sleep(0.01)

    def run_action(self, action, folder=None, subfolders=True):
        async def run(client):
            more = {"folder": str(folder)} if folder else {}
            found = (await (await client.get("/suaveplan/folder", params={"action": action, "subfolders": int(subfolders),
                                                                          **more})).json())["found"]
            # only a decrypt is given the password
            response = await client.post("/suaveplan/folder", json={"action": action, "subfolders": subfolders, **more,
                                                                    **({"password": "pw"} if action == "decrypt" else {})})
            while (job := await (await client.get("/suaveplan/folder")).json())["running"]:
                await asyncio.sleep(0.01)
            return found, response.status, job
        return serve(run)

    def test_encrypts_then_decrypts_the_output_folder(self):
        done = {"total": 1, "done": 1, "failed": [], "running": False, "cancel": False, "cancelled": False, "skipped": []}

        found, status, job = self.run_action("encrypt")
        self.assertEqual(found, {"folder": str(self.output.resolve()), "count": 1, "bytes": 5, "extensions": {"png": 1},
                                 "over_limit": 0, "other_key": 0, "old_format": 0, "samples": ["a.png"]})
        self.assertEqual((status, job), (200, {"action": "encrypt", **done}))
        # the names are hidden unless the setting says otherwise
        [package] = self.output.iterdir()
        self.assertRegex(package.name, r"^[0-9a-f]{32}\.png$")
        self.assertTrue(is_sealed(package))

        found, status, job = self.run_action("decrypt")
        self.assertEqual((found["count"], found["extensions"]), (1, {}))
        self.assertEqual((status, job), (200, {"action": "decrypt", **done}))
        self.assertEqual({path.name: path.read_bytes() for path in self.output.iterdir()}, {"a.png": b"hello"})

    def test_the_saved_setting_leaves_the_names_as_they_are(self):
        folder_settings.set_settings(hide_names=False)

        self.run_action("encrypt")

        self.assertTrue(is_sealed(self.output / "a.png"))
        self.run_action("decrypt")
        self.assertEqual((self.output / "a.png").read_bytes(), b"hello")

    def test_decrypt_skips_what_another_key_sealed_and_says_so(self):
        (self.output / "mine.png").write_bytes(sealed_samples.sealed(b"hello", name="mine.png"))
        (self.output / "other.png").write_bytes(
            sealed_file.seal_file(bytes(PrivateKey.generate().public_key), b"hello", sealed_samples.info()))

        found, status, job = self.run_action("decrypt")

        self.assertEqual((found["count"], found["other_key"], found["old_format"], found["over_limit"]), (1, 1, 0, 0))
        self.assertEqual((status, job["done"], job["failed"], job["skipped"]), (200, 1, [], ["other.png: sealed with another key"]))
        self.assertEqual((self.output / "mine.png").read_bytes(), b"hello")

    def test_upgrade_counts_and_changes_the_files_of_the_first_format(self):
        (self.output / "old.png").write_bytes(sealed_samples.sealed_format1(b"hello"))
        (self.output / "new.png").write_bytes(sealed_samples.sealed(b"hello"))
        folder_settings.set_settings(hide_names=False)

        found, status, job = self.run_action("upgrade")

        self.assertEqual((found["count"], found["old_format"], found["other_key"]), (1, 1, 0))
        self.assertEqual((status, job["action"], job["done"], job["failed"], job["skipped"]), (200, "upgrade", 1, [], []))
        self.assertEqual(sealed_file.parse((self.output / "old.png").read_bytes()).version, 2)

    def test_the_type_list_decides_what_is_encrypted(self):
        (self.output / "a.txt").write_bytes(b"hello")
        folder_settings.set_settings(types="txt", hide_names=False)

        self.assertEqual(self.run_action("encrypt")[1], 200)

        self.assertTrue(is_sealed(self.output / "a.txt"))
        self.assertFalse(is_sealed(self.output / "a.png"))

    def test_works_on_another_folder(self):
        (self.pics / "x.png").write_bytes(b"hello")
        (self.pics / "sub" / "y.png").write_bytes(b"hello")
        folder_settings.set_settings(hide_names=False)

        found, status, _ = self.run_action("encrypt", self.pics, subfolders=False)

        self.assertEqual((found["count"], status), (1, 200))
        self.assertTrue(is_sealed(self.pics / "x.png"))
        self.assertFalse(is_sealed(self.pics / "sub" / "y.png"))
        self.assertFalse(is_sealed(self.output / "a.png"))

    def test_a_refused_folder_is_400_with_its_reason(self):
        keys = str(sealed_keys.key_directory())

        [(status, answer), (counted, count_answer)] = send(change_folder("encrypt", folder=keys),
                                                           ("GET", f"/suaveplan/folder?action=encrypt&folder={keys}", None))

        self.assertEqual((status, answer), (400, {"error": folder_access.KEYS}))
        self.assertEqual((counted, count_answer), (400, {"error": folder_access.KEYS}))
        self.assertFalse(key_routes.folder_job["running"])

    def test_the_size_limit_skips_and_lists(self):
        folder_settings.set_settings(max_mb=1)
        (self.output / "big.png").write_bytes(b"x" * 1_100_000)

        found, status, job = self.run_action("encrypt")

        self.assertEqual((status, found["count"], found["over_limit"]), (200, 1, 1))
        self.assertEqual((job["done"], job["skipped"]), (1, ["big.png: over the size limit"]))
        self.assertFalse(is_sealed(self.output / "big.png"))

    def test_cancel(self):
        for name in ("b.png", "c.png"):
            (self.output / name).write_bytes(b"hello")
        started, release = threading.Event(), threading.Event()

        def wait(path, action, key, hide_names):
            started.set()
            release.wait(10)

        async def run(client):
            await client.post("/suaveplan/folder", json={"action": "encrypt"})
            await asyncio.to_thread(started.wait, 10)
            busy = await client.post("/suaveplan/folder", json={"action": "encrypt"})
            cancelled = await (await client.post("/suaveplan/folder/cancel")).json()
            release.set()
            while (job := await (await client.get("/suaveplan/folder")).json())["running"]:
                await asyncio.sleep(0.01)
            return busy.status, cancelled["cancel"], job

        with mock.patch.object(folder_sealing, "_change_file", wait):
            busy, cancel, job = serve(run)

        self.assertEqual((busy, cancel), (409, True))
        self.assertEqual((job["cancelled"], job["done"], job["total"]), (True, 1, 3))

    def test_browsing_and_counting_what_is_sealed_need_the_key_unlocked(self):
        browse = ("GET", "/suaveplan/folder?action=decrypt", None), ("GET", f"/suaveplan/folder/browse?path={self.temp}", None)
        sealed_keys.lock()

        self.assertEqual([status for status, _ in send(*browse, ("GET", "/suaveplan/folder?action=upgrade", None))], [423] * 3)

        sealed_keys.unlock("pw")
        [(count, _), (status, listing)] = send(*browse)

        self.assertEqual((count, status), (200, 200))
        refused = {folder["name"]: folder["refused"] for folder in listing["folders"]}
        self.assertEqual((refused["__suaveplan"], refused["output"]), (folder_access.KEYS, None))

    def test_the_queue_only_blocks_folders_that_overlap_output_or_input(self):
        (self.pics / "x.png").write_bytes(b"hello")
        busy = comfy_server(queued=1)

        [(status, _)] = send(change_folder("encrypt", folder=str(self.pics)), server=busy)
        self.wait_for_the_job()
        [(blocked, answer)] = send(change_folder("encrypt"), server=busy)

        self.assertEqual((status, blocked), (200, 409))
        self.assertIn("queue", answer["error"])

    def test_settings_round_trip(self):
        default = {"types": folder_settings.DEFAULT_TYPES.split(","), "max_mb": 500, "hide_names": True}
        self.assertEqual(send(("GET", "/suaveplan/folder/settings", None)),
                         [(200, {**default, "default_types": folder_settings.DEFAULT_TYPES})])

        saved = {"types": ["png", "gif"], "max_mb": 20, "hide_names": False}
        self.assertEqual(send(("POST", "/suaveplan/folder/settings", {"types": "png, GIF", "max_mb": 20, "hide_names": False}),
                              ("GET", "/suaveplan/folder/settings", None)),
                         [(200, saved), (200, {**saved, "default_types": folder_settings.DEFAULT_TYPES})])

        [(status, answer)] = send(("POST", "/suaveplan/folder/settings", {"types": "png,exe"}))
        self.assertEqual(status, 400)
        self.assertIn("exe", answer["error"])

    def assert_the_private_key_opens(self, path):
        sealed_keys.unlock("pw")
        self.assertEqual(sealed_keys.open_file(sealed_file.parse(path.read_bytes())), b"hello")

    def test_encrypts_while_locked_as_the_public_key_does_it(self):
        folder_settings.set_settings(hide_names=False)
        sealed_keys.lock()

        found, status, job = self.run_action("encrypt")

        # no file is named to whoever asks while it is locked
        self.assertEqual((found["count"], found["extensions"], found["samples"]), (1, {"png": 1}, []))
        self.assertEqual((status, job["done"], job["failed"]), (200, 1, []))
        self.assertFalse(sealed_keys.is_unlocked())
        self.assert_the_private_key_opens(self.output / "a.png")

    def test_a_public_key_alone_encrypts_a_folder(self):
        folder_settings.set_settings(hide_names=False)
        sealed_keys.clear_key("private", "pw")

        _, status, job = self.run_action("encrypt")

        self.assertEqual((status, job["done"], job["failed"]), (200, 1, []))
        self.assertTrue(is_sealed(self.output / "a.png"))

    def test_while_locked_too_the_public_key_must_be_the_private_keys(self):
        other = base64.b64encode(bytes(PrivateKey.generate().public_key)).decode()
        sealed_keys.save_keys(public_text=other, password="pw")
        sealed_keys.lock()

        [(status, answer)] = send(change_folder("encrypt"))

        self.assertEqual(status, 400)
        self.assertIn("public key", answer["error"])
        self.assertEqual((self.output / "a.png").read_bytes(), b"hello")

    def test_a_key_stored_before_its_public_key_was_noted_is_unlocked_once_first(self):
        folder_settings.set_settings(hide_names=False)
        (sealed_keys.key_directory() / sealed_keys.OWN_KEY).unlink()
        sealed_keys.lock()

        [(status, answer)] = send(change_folder("encrypt"))

        self.assertEqual(status, 423)
        self.assertIn("once", answer["error"])
        self.assertEqual((self.output / "a.png").read_bytes(), b"hello")

        sealed_keys.unlock("pw")
        sealed_keys.lock()
        self.run_action("encrypt")

        self.assert_the_private_key_opens(self.output / "a.png")

    def test_upgrade_needs_the_unlocked_key_and_decrypt_the_password(self):
        (self.output / "old.png").write_bytes(sealed_samples.sealed_format1(b"hello"))
        sealed_keys.lock()

        # a password cannot stand in for the unlocked key
        locked = send(change_folder("upgrade"), change_folder("upgrade", password="pw"))

        self.assertEqual(locked, [(423, {"error": key_routes.LOCKED})] * 2)
        self.assertEqual(sealed_file.parse((self.output / "old.png").read_bytes()).version, 1)
        self.assertFalse(key_routes.folder_job["running"])

        # nor an unlocked key for the password of a decrypt
        sealed_keys.unlock("pw")
        self.assertEqual(send(change_folder("decrypt", password="nope")), [(403, {"error": "Wrong password."})])
        self.assertTrue(is_sealed(self.output / "old.png"))

    def test_leaves_the_folder_alone_when_it_should(self):
        [(status, answer)] = send(change_folder("encrypt"), server=comfy_server(queued=1))
        self.assertEqual(status, 409)
        self.assertIn("queue", answer["error"])

        other = base64.b64encode(bytes(PrivateKey.generate().public_key)).decode()
        sealed_keys.save_keys(public_text=other, password="pw")
        [(status, answer)] = send(change_folder("encrypt"))
        self.assertEqual(status, 400)
        self.assertIn("public key", answer["error"])
        # an upgrade seals afresh to the stored public key too
        [(status, answer)] = send(change_folder("upgrade"))
        self.assertEqual(status, 400)
        self.assertIn("public key", answer["error"])

        self.assertEqual((self.output / "a.png").read_bytes(), b"hello")


class PictureRouteTest(TempKeysTest):
    def setUp(self):
        super().setUp()
        sealed_keys.generate_keys("pw")
        self.input = self.temp / "input"
        self.input.mkdir()
        self.addCleanup(folder_paths.set_input_directory, folder_paths.get_input_directory())
        folder_paths.set_input_directory(str(self.input))
        self.plain = jpg({})
        self.sealed = seal(self.plain)
        (self.input / "sealed.png").write_bytes(self.sealed)
        (self.input / "plain.jpg").write_bytes(self.plain)

    def ask(self, image):
        async def run(client):
            response = await client.post("/suaveplan/picture", json={"image": image})
            kind, sealed, cache = (response.headers.get(name)
                                   for name in ("Content-Type", "Suaveplan-Sealed", "Cache-Control"))
            return response.status, await response.read(), (kind, sealed, cache)
        return serve(run)

    def test_an_encrypted_picture_is_noise_until_the_key_is_unlocked(self):
        self.assertEqual(self.ask("sealed.png"), (200, self.sealed, ("image/png", "1", "no-store")))

        sealed_keys.unlock("pw")

        self.assertEqual(self.ask("sealed.png"), (200, self.plain, ("image/jpeg", "1", "no-store")))

    def test_shows_a_file_of_either_format_once_unlocked(self):
        sealed_keys.unlock("pw")
        for name, data in (("new.png", sealed_samples.sealed(self.plain)), ("old.png", sealed_samples.sealed_format1(self.plain))):
            (self.input / name).write_bytes(data)
            self.assertEqual(self.ask(name), (200, self.plain, ("image/jpeg", "1", "no-store")), name)

    def test_an_ordinary_picture_is_sent_as_it_is(self):
        self.assertEqual(self.ask("plain.jpg"), (200, self.plain, ("image/jpeg", "0", "no-store")))

    def test_what_cannot_be_shown_stays_noise(self):
        sealed_keys.unlock("pw")
        # sealed to somebody else in either format, and sealed but not a picture
        somebody = PrivateKey.generate().public_key
        other = sealed_file.seal_file(bytes(somebody), self.plain, sealed_samples.info())
        old_other = sealed_samples.format1(SealedBox(somebody).encrypt(self.plain))
        for name, data in (("other.png", other), ("old_other.png", old_other), ("text.png", seal(b"not a picture"))):
            (self.input / name).write_bytes(data)
            self.assertEqual(self.ask(name), (200, data, ("image/png", "1", "no-store")), name)

    def test_only_files_inside_comfyuis_folders(self):
        (self.temp / "outside.png").write_bytes(self.sealed)
        sealed_keys.unlock("pw")
        for name in ("../outside.png", str(self.temp / "outside.png"), "missing.png"):
            self.assertEqual(self.ask(name)[0], 404, name)


if __name__ == "__main__":
    unittest.main()
