import base64
import io
import os
import re
import unittest
from unittest import mock

from nacl.public import PrivateKey
from PIL import Image

import sealed_samples
from temp_keys import TempKeysTest, link_folder
from suaveplan.sealed_images import folder_sealing, sealed_file, sealed_keys
from suaveplan.sealed_images.folder_sealing import change_files, scan
from suaveplan.sealed_images.folder_settings import DEFAULT_TYPES
from suaveplan.sealed_images.image_formats import encode, is_sealed

PICTURE = Image.new("RGB", (4, 4), (10, 20, 30))
PNG = encode(PICTURE, {"format": "png", "compress_level": 4}, {})
WEBP = encode(PICTURE, {"format": "webp", "lossless": True, "quality": 90, "method": 4}, {})
JPG = encode(PICTURE, {"format": "jpg", "quality": 95, "progressive": False}, {})
LARGE = encode(Image.new("RGB", (300, 200), (10, 20, 30)), {"format": "png", "compress_level": 4}, {})
LARGE_WEBP = encode(Image.new("RGB", (300, 200), (10, 20, 30)), {"format": "webp", "lossless": True, "quality": 90, "method": 4}, {})
HASHED = re.compile(r"^[0-9a-f]{32}\.png$")


def seal(data):
    return sealed_samples.sealed(data)


class FolderSealingTest(TempKeysTest):
    def setUp(self):
        super().setUp()
        sealed_keys.generate_keys("pw")
        self.key = sealed_keys.private_key("pw")
        self.public_key = bytes(self.key.public_key)
        self.folder = self.temp / "output"
        self.folder.mkdir()

    def write(self, name, data):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def contents(self):
        return {path.relative_to(self.folder).as_posix(): path.read_bytes()
                for path in self.folder.rglob("*") if path.is_file()}

    def candidates(self, encrypt, folder=None):
        root = os.path.realpath(folder or self.folder)
        return sorted(os.path.relpath(path, root).replace(os.sep, "/")
                      for path in scan(folder or self.folder, "encrypt" if encrypt else "decrypt", DEFAULT_TYPES.split(","),
                                       public_key=self.public_key)["paths"])

    def change(self, action, hide_names=False, paths=None):
        progress = {"done": 0, "failed": [], "running": True, "cancel": False, "cancelled": False}
        paths = paths or scan(self.folder, action, DEFAULT_TYPES.split(","), public_key=self.public_key)["paths"]
        change_files(self.folder, paths, action, self.key, hide_names, progress)
        return progress

    def info(self, name):
        return sealed_file.open_info(sealed_file.parse((self.folder / name).read_bytes()), self.key)

    def thumbnail(self, name):
        return sealed_file.open_thumbnail(sealed_file.parse((self.folder / name).read_bytes()), self.key)

    def stamp(self, files):
        """Gives each file its own access and modification time, and returns them by file name."""
        times = {}
        for number, name in enumerate(files):
            # Windows keeps times to 100 ns
            times[os.path.basename(name)] = (10 ** 18 + 100 * number, 10 ** 18 + 100_000 + 100 * number)
            os.utime(self.folder / name, ns=times[os.path.basename(name)])
        return times

    def test_encrypt_hides_the_names_and_decrypt_gives_everything_back(self):
        files = {"a.png": PNG, "2026-12-05/b.jpg": JPG, "2026-12-05/clips/c.mp4": os.urandom(5000),
                 "日本語 のファイル.png": PNG, "y" * 146 + ".png": PNG}
        for name, data in {**files, "notes.txt": b"hi"}.items():
            self.write(name, data)
        times = self.stamp(files)

        self.assertEqual(self.change("encrypt", hide_names=True),
                         {"done": 5, "failed": [], "running": False, "cancel": False, "cancelled": False})

        packages = self.contents()
        packages.pop("notes.txt")
        self.assertEqual(sorted(os.path.dirname(name) for name in packages), sorted(os.path.dirname(name) for name in files))
        for package in packages:
            self.assertRegex(os.path.basename(package), HASHED)
            self.assertTrue(is_sealed(self.folder / package))
            info = self.info(package)
            self.assertEqual(sealed_file.package_name(info.salt, info.name), os.path.basename(package))
            # an access time is the file system's to change as the files are read
            self.assertEqual(info.mtime_ns, times[info.name][1])
            self.assertEqual((self.folder / package).stat().st_mtime_ns, info.mtime_ns)
        infos = {package: self.info(package) for package in packages}
        self.assertEqual(sorted(info.name for info in infos.values()), sorted(os.path.basename(name) for name in files))

        self.assertEqual(self.change("decrypt"), {"done": 5, "failed": [], "running": False, "cancel": False, "cancelled": False})

        for package, info in infos.items():
            stat = (self.folder / os.path.dirname(package) / info.name).stat()
            self.assertEqual((stat.st_atime_ns, stat.st_mtime_ns), (info.atime_ns, info.mtime_ns), info.name)
        self.assertEqual(self.contents(), {**files, "notes.txt": b"hi"})

    def test_names_not_hidden_replaces_in_place(self):
        files = {"a.png": PNG, "2026-12-05/b.jpg": JPG, "日本語 のファイル.png": PNG}
        for name, data in files.items():
            self.write(name, data)
        times = self.stamp(files)

        self.assertEqual(self.change("encrypt")["done"], 3)

        self.assertEqual(sorted(self.contents()), sorted(files))
        for name in files:
            self.assertTrue(is_sealed(self.folder / name), name)
            self.assertEqual(self.info(name).name, os.path.basename(name))
            self.assertEqual((self.folder / name).stat().st_mtime_ns, times[os.path.basename(name)][1], name)

        self.assertEqual(self.change("decrypt")["failed"], [])

        self.assertEqual(self.contents(), files)

    def test_decrypt_never_overwrites(self):
        self.write("a.png", b"mine")
        self.write("p1.png", seal(PNG))
        self.write("p2.png", seal(PNG))
        self.write("b.png", sealed_samples.sealed(JPG, name="b.png"))

        self.assertEqual(self.change("decrypt")["failed"], [])

        # the package that holds its own name is replaced in place
        self.assertEqual(self.contents(), {"a.png": b"mine", "a_1.png": PNG, "a_2.png": PNG, "b.png": JPG})

    def test_a_name_inside_a_file_cannot_leave_the_folder(self):
        names = ("../escape.png", "sub/x.png", "..", "")
        for number, name in enumerate(names):
            self.write(f"p{number}.png", sealed_samples.sealed(PNG, name=name))
        before = self.contents()

        with self.assertLogs(level="WARNING"):
            progress = self.change("decrypt")

        self.assertEqual(len(progress["failed"]), len(names))
        self.assertEqual(self.contents(), before)
        self.assertFalse((self.temp / "escape.png").exists())

    def test_a_crash_between_write_and_remove_leaves_both_files(self):
        remove = os.remove

        def fail_for(path):
            def remove_except(target, *rest):
                if os.path.samefile(target, path):
                    raise PermissionError("in use")
                remove(target, *rest)
            return remove_except

        self.write("a.png", PNG)
        with mock.patch("os.remove", fail_for(self.folder / "a.png")), self.assertLogs(level="WARNING"):
            progress = self.change("encrypt", hide_names=True)

        self.assertEqual(len(progress["failed"]), 1)
        self.assertTrue(progress["failed"][0].startswith("a.png: "), progress["failed"])
        contents = self.contents()
        self.assertEqual(contents.pop("a.png"), PNG)
        [package] = contents
        self.assertEqual(sealed_file.open_image(sealed_file.parse(contents[package]), self.key), PNG)

        (self.folder / "a.png").unlink()
        with mock.patch("os.remove", fail_for(self.folder / package)), self.assertLogs(level="WARNING"):
            progress = self.change("decrypt")

        self.assertEqual(len(progress["failed"]), 1)
        self.assertEqual(self.contents()["a.png"], PNG)
        self.assertTrue(is_sealed(self.folder / package))

    def test_a_file_the_private_key_cannot_open_is_not_encrypted(self):
        # a public key that does not belong to the private key
        other = base64.b64encode(bytes(PrivateKey.generate().public_key)).decode()
        sealed_keys.save_keys(public_text=other, password="pw")
        self.write("a.png", PNG)

        with self.assertLogs(level="WARNING"):
            progress = self.change("encrypt", hide_names=True)

        # no package is left either
        self.assertEqual(self.contents(), {"a.png": PNG})
        self.assertEqual((progress["done"], progress["running"], len(progress["failed"])), (1, False, 1))
        self.assertTrue(progress["failed"][0].startswith("a.png: "), progress["failed"])

    def test_a_video_is_sealed_with_the_thumbnail_of_its_first_frame(self):
        clip = sealed_samples.video((512, 256))
        self.write("clip.mp4", clip)

        self.assertEqual(self.change("encrypt")["failed"], [])
        self.assertEqual(Image.open(io.BytesIO(self.thumbnail("clip.mp4"))).size, (256, 128))

        self.change("decrypt")
        self.assertEqual((self.folder / "clip.mp4").read_bytes(), clip)

    def test_pictures_get_a_thumbnail_only_when_large(self):
        self.write("large.png", LARGE)
        self.write("small.png", PNG)
        self.write("clip.mp4", os.urandom(3000))

        self.change("encrypt")

        self.assertEqual(Image.open(io.BytesIO(self.thumbnail("large.png"))).size, (256, 171))
        self.assertEqual((self.thumbnail("small.png"), self.thumbnail("clip.mp4")), (b"", b""))

    def test_a_name_taken_by_another_package_draws_a_new_salt(self):
        taken, wanted = bytes(16), bytes([1]) * 16
        self.write(sealed_file.package_name(taken, "a.png"), b"taken")
        self.write("a.png", PNG)

        with mock.patch.object(sealed_file, "new_salt", side_effect=[taken, wanted]):
            self.change("encrypt", hide_names=True, paths=[str(self.folder / "a.png")])

        package = sealed_file.package_name(wanted, "a.png")
        self.assertEqual(sorted(self.contents()), sorted([sealed_file.package_name(taken, "a.png"), package]))
        self.assertEqual(self.info(package).salt, wanted)

    def test_logs_never_name_the_original(self):
        package = "0123456789abcdef0123456789abcdef.png"
        self.write(package, sealed_samples.sealed(PNG, name="holiday.png"))
        def failing():
            return mock.patch.object(sealed_keys, "write_whole", side_effect=OSError("cannot write holiday.png"))

        with failing(), self.assertLogs(level="WARNING") as logs:
            self.change("decrypt")

        self.assertIn(package, "\n".join(logs.output))
        self.assertNotIn("holiday", "\n".join(logs.output))

        self.write("holiday.png", PNG)
        self.write("other.png", PNG)
        paths = [str(self.folder / "holiday.png"), str(self.folder / "other.png")]
        with failing(), self.assertLogs(level="WARNING") as logs:
            self.change("encrypt", paths=paths)

        self.assertIn("file 1 of 2", "\n".join(logs.output))
        self.assertNotIn("holiday", "\n".join(logs.output))

    def test_takes_only_the_files_the_choice_concerns(self):
        self.write("plain.png", PNG)
        self.write("sealed.png", seal(b"secret"))
        self.write("empty", b"")

        self.assertEqual(self.candidates(True), ["plain.png"])
        self.assertEqual(self.candidates(False), ["sealed.png"])

    def test_a_png_that_is_really_webp_or_jpeg_gets_its_extension_back(self):
        # files of the first format, which kept no names
        for name, data in (("a.png", WEBP), ("b.png", JPG), ("c.png", PNG), ("d.dat", JPG)):
            self.write(name, sealed_samples.sealed_format1(data))
        self.write("b.jpg", b"already here")

        self.change("decrypt")

        self.assertEqual(self.contents(), {"a.webp": WEBP, "b.jpg": b"already here", "b_1.jpg": JPG, "c.png": PNG,
                                           "d.dat": JPG})

    def test_a_file_of_the_first_format_keeps_its_own_times(self):
        self.write("old.png", sealed_samples.sealed_format1(PNG))
        os.utime(self.folder / "old.png", ns=(10 ** 18, 10 ** 18 + 500))

        self.change("decrypt")

        self.assertEqual((self.folder / "old.png").stat().st_mtime_ns, 10 ** 18 + 500)

    def test_a_file_that_fails_does_not_stop_the_rest(self):
        damaged = sealed_samples.format1(b"sealed to nobody")
        self.write("a.png", damaged)
        self.write("b.txt", sealed_samples.sealed_format1(b"fine"))

        with self.assertLogs(level="WARNING"):
            progress = self.change("decrypt")

        self.assertEqual(self.contents(), {"a.png": damaged, "b.txt": b"fine"})
        self.assertEqual((progress["done"], len(progress["failed"])), (2, 1))

    def test_does_not_follow_links_out_of_the_folder(self):
        outside = self.temp / "outside"
        outside.mkdir()
        (outside / "keep.png").write_bytes(b"mine")
        link_folder(outside, self.folder / "link")
        self.write("a.png", b"x")

        self.assertEqual(self.candidates(True), ["a.png"])

    def test_an_output_folder_that_is_itself_a_link_is_followed(self):
        self.write("a.png", b"x")
        link_folder(self.folder, self.temp / "shared")

        self.assertEqual(self.candidates(True, self.temp / "shared"), ["a.png"])

    def test_cancel_stops_after_the_file_in_hand(self):
        for name in ("a.png", "b.png", "c.png"):
            self.write(name, PNG)
        progress = {"done": 0, "failed": [], "running": True, "cancel": False, "cancelled": False}
        change_file = folder_sealing._change_file

        def change_then_cancel(path, action, key, hide_names):
            change_file(path, action, key, hide_names)
            progress["cancel"] = True

        paths = scan(self.folder, "encrypt", ["png"])["paths"]
        with mock.patch.object(folder_sealing, "_change_file", change_then_cancel):
            change_files(self.folder, paths, "encrypt", self.key, False, progress)

        self.assertEqual((progress["done"], progress["cancelled"], progress["running"]), (1, True, False))
        self.assertEqual(sorted(name for name, data in self.contents().items() if data == PNG), ["b.png", "c.png"])
        self.assertEqual(self.candidates(False), ["a.png"])

    def test_types_decide_what_encrypt_takes(self):
        for name in ("a.PNG", "b.webp", "notes.txt", "noext"):
            self.write(name, b"x")

        found = scan(self.folder, "encrypt", ["png", "webp"])

        self.assertEqual(sorted(os.path.basename(path) for path in found["paths"]), ["a.PNG", "b.webp"])
        self.assertEqual(found["extensions"], {"png": 1, "webp": 1})

    def test_the_size_limit_skips_and_lists(self):
        self.write("sub/big.png", b"x" * 100)
        self.write("small.png", b"x" * 10)

        found = scan(self.folder, "encrypt", ["png"], max_bytes=50)

        self.assertEqual([os.path.basename(path) for path in found["paths"]], ["small.png"])
        self.assertEqual(found["skipped"], [("sub/big.png", "over the size limit")])
        self.assertEqual(found["bytes"], 10)

    def test_decrypt_ignores_types_and_limit(self):
        self.write("a.dat", seal(b"x" * 100))
        self.write("b.png", PNG)

        found = scan(self.folder, "decrypt", ["gif"], max_bytes=1, public_key=self.public_key)

        self.assertEqual([os.path.basename(path) for path in found["paths"]], ["a.dat"])
        self.assertEqual((found["skipped"], found["extensions"]), ([], {}))
        self.assertEqual(found["bytes"], (self.folder / "a.dat").stat().st_size)

    def test_without_subfolders(self):
        self.write("a.png", b"x")
        self.write("sub/b.png", b"x")

        found = scan(self.folder, "encrypt", ["png"], subfolders=False)

        self.assertEqual([os.path.basename(path) for path in found["paths"]], ["a.png"])

    def test_the_scan_tells_whose_key_each_sealed_file_is_sealed_to(self):
        self.write("mine.png", seal(PNG))
        self.write("other.png", sealed_file.seal_file(bytes(PrivateKey.generate().public_key), PNG, sealed_samples.info()))
        self.write("old.png", sealed_samples.sealed_format1(PNG))
        self.write("plain.png", PNG)

        decrypt = scan(self.folder, "decrypt", public_key=self.public_key)
        upgrade = scan(self.folder, "upgrade", public_key=self.public_key)

        self.assertEqual(sorted(os.path.basename(path) for path in decrypt["paths"]), ["mine.png", "old.png"])
        self.assertEqual(decrypt["skipped"], [("other.png", "sealed with another key")])
        self.assertEqual(decrypt["keys"], {"mine": 1, "other": 1, "old": 1})
        self.assertEqual(decrypt["bytes"], sum((self.folder / name).stat().st_size for name in ("mine.png", "old.png")))
        self.assertEqual([os.path.basename(path) for path in upgrade["paths"]], ["old.png"])
        self.assertEqual((upgrade["skipped"], upgrade["keys"]), ([], {"mine": 1, "other": 1, "old": 1}))
        self.assertEqual(scan(self.folder, "encrypt", ["png"])["keys"], {"mine": 0, "other": 0, "old": 0})

    def test_a_sealed_file_that_cannot_be_read_is_left_to_the_job_to_list(self):
        self.write("cut.png", seal(PNG)[:1000])

        found = scan(self.folder, "decrypt", public_key=self.public_key)

        self.assertEqual(([os.path.basename(path) for path in found["paths"]], found["keys"]),
                         (["cut.png"], {"mine": 0, "other": 0, "old": 0}))
        self.assertEqual(scan(self.folder, "upgrade", public_key=self.public_key)["paths"], [])
        with self.assertLogs(level="WARNING"):
            progress = self.change("decrypt")
        self.assertEqual((progress["done"], len(progress["failed"])), (1, 1))

    def test_upgrade_gives_a_file_of_the_first_format_its_name_thumbnail_and_hashed_name(self):
        self.write("shot.png", sealed_samples.sealed_format1(LARGE_WEBP))
        os.utime(self.folder / "shot.png", ns=(10 ** 18, 10 ** 18 + 500))

        self.assertEqual(self.change("upgrade", hide_names=True)["failed"], [])

        [package] = self.contents()
        self.assertRegex(package, HASHED)
        info = self.info(package)
        # the extension is the one the picture really has
        self.assertEqual((info.name, info.mtime_ns), ("shot.webp", 10 ** 18 + 500))
        self.assertEqual(sealed_file.package_name(info.salt, info.name), package)
        self.assertEqual((self.folder / package).stat().st_mtime_ns, 10 ** 18 + 500)
        self.assertEqual(Image.open(io.BytesIO(self.thumbnail(package))).size, (256, 171))
        self.assertEqual(sealed_file.parse((self.folder / package).read_bytes()).version, 2)

        self.change("decrypt")

        self.assertEqual(self.contents(), {"shot.webp": LARGE_WEBP})

    def test_upgrade_replaces_the_file_in_place_when_names_are_not_hidden(self):
        self.write("shot.png", sealed_samples.sealed_format1(LARGE_WEBP))
        self.write("small.png", sealed_samples.sealed_format1(PNG))
        self.write("new.png", seal(PNG))
        before = (self.folder / "new.png").read_bytes()

        self.assertEqual(self.change("upgrade")["failed"], [])

        self.assertEqual(sorted(self.contents()), ["new.png", "shot.png", "small.png"])
        self.assertEqual((self.info("shot.png").name, self.info("small.png").name), ("shot.webp", "small.png"))
        self.assertEqual(self.thumbnail("small.png"), b"")
        self.assertEqual((self.folder / "new.png").read_bytes(), before)

    def test_upgrade_leaves_a_file_the_key_cannot_open_as_it_was(self):
        damaged = sealed_samples.format1(b"sealed to nobody")
        self.write("a.png", damaged)

        with self.assertLogs(level="WARNING"):
            progress = self.change("upgrade", hide_names=True)

        self.assertEqual(self.contents(), {"a.png": damaged})
        self.assertEqual((progress["done"], len(progress["failed"])), (1, 1))

    def test_an_unknown_action_is_refused(self):
        with self.assertRaisesRegex(ValueError, "erase"):
            scan(self.folder, "erase")


if __name__ == "__main__":
    unittest.main()
