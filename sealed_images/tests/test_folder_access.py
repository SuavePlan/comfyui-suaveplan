import os
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

from temp_keys import TempKeysTest, link_folder
import folder_paths
from suaveplan.sealed_images import sealed_keys
from suaveplan.sealed_images import folder_access
from suaveplan.sealed_images.folder_access import browse, check_folder, overlaps


class FolderAccessTest(TempKeysTest):
    def setUp(self):
        super().setUp()
        # self.temp is the user folder, so the install is built under it and everything else outside it
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        self.outside = Path(outside.name)
        self.comfy = self.temp / "comfy"
        self.home = self.outside / "home"
        for path in ("models/loras/style", "custom_nodes", "user", "output/2026-12-06", "output/loras", "input", "temp"):
            (self.comfy / path).mkdir(parents=True)
        (self.home / "Pictures").mkdir(parents=True)
        (self.outside / "pics").mkdir()
        # ComfyUI also registers a folder for the models it saves inside the output folder
        registered = {"loras": ([str(self.comfy / "models/loras"), str(self.comfy / "output/loras")], set()),
                      "custom_nodes": ([str(self.comfy / "custom_nodes")], set())}
        with ExitStack() as patches:
            patches.enter_context(mock.patch.object(folder_paths, "base_path", str(self.comfy)))
            patches.enter_context(mock.patch.object(folder_paths, "models_dir", str(self.comfy / "models")))
            patches.enter_context(mock.patch.object(folder_paths, "folder_names_and_paths", registered))
            patches.enter_context(mock.patch.object(folder_paths, "output_directory", str(self.comfy / "output")))
            patches.enter_context(mock.patch.object(folder_paths, "input_directory", str(self.comfy / "input")))
            patches.enter_context(mock.patch.object(folder_paths, "temp_directory", str(self.comfy / "temp")))
            patches.enter_context(mock.patch("os.path.expanduser", return_value=str(self.home)))
            self.addCleanup(patches.pop_all().close)
        folder_paths.set_user_directory(str(self.comfy / "user"))
        # a relative path would mean a folder of wherever the server was started
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.outside)

    def test_refuses(self):
        (self.outside / "a file.png").write_bytes(b"x")
        link_folder(self.comfy / "models", self.outside / "pics" / "link")
        reasons = {}
        for name, path in {
            "keys": sealed_keys.key_directory(),
            "user": self.comfy / "user",
            "install": self.comfy,
            "everything": self.temp,
            "models": self.comfy / "models/loras/style",
            "saved models": self.comfy / "output/loras",
            "custom nodes": self.comfy / "custom_nodes",
            "home": self.home,
            "root": Path(self.temp.anchor),
            "file": self.outside / "a file.png",
            "missing": self.outside / "missing",
            "blank": "",
            "relative": "pics",
            "link": self.outside / "pics" / "link",
        }.items():
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, r"\S") as raised:
                check_folder(str(path))
            reasons[name] = str(raised.exception)
        self.assertEqual(len({reasons[name] for name in ("keys", "install", "models", "root")}), 4)

    def test_allows(self):
        for path in (self.comfy / "output", self.comfy / "output/2026-12-06", self.comfy / "input", self.comfy / "temp",
                     self.outside / "pics", self.home / "Pictures"):
            with self.subTest(path=path):
                self.assertEqual(check_folder(str(path)), str(path.resolve()))

    def test_an_output_folder_inside_the_user_folder_is_allowed(self):
        output = self.comfy / "user/output"
        output.mkdir()

        with mock.patch.object(folder_paths, "output_directory", str(output)):
            self.assertEqual(check_folder(str(output)), str(output.resolve()))
        with self.assertRaisesRegex(ValueError, r"\S"):
            check_folder(str(self.comfy / "user"))

    def test_overlaps(self):
        pics = self.outside / "pics"
        self.assertTrue(overlaps(str(pics), str(pics)))
        self.assertTrue(overlaps(str(self.outside), str(pics)))
        self.assertTrue(overlaps(str(pics), str(self.outside)))
        self.assertFalse(overlaps(str(pics), str(self.home)))

    def test_browse_lists_only_folders(self):
        pics = self.outside / "pics"
        for name in ("beta", "Alpha", "gamma"):
            (pics / name).mkdir()
        (pics / "a file.png").write_bytes(b"x")
        link_folder(self.comfy / "models", pics / "Link")

        listing = browse(str(pics))

        self.assertEqual((listing["path"], listing["refused"]), (str(pics.resolve()), None))
        self.assertEqual(listing["parent"], str(self.outside.resolve()))
        self.assertEqual([folder["name"] for folder in listing["folders"]], ["Alpha", "beta", "gamma", "Link"])
        self.assertEqual([folder["refused"] for folder in listing["folders"]], [None, None, None, "A link, not followed"])

        install = browse(str(self.comfy))
        self.assertEqual(install["refused"], folder_access.INSTALL)
        refused = {folder["name"]: folder["refused"] for folder in install["folders"]}
        self.assertEqual(refused["output"], None)
        for name in ("user", "models", "custom_nodes"):
            self.assertRegex(refused[name], r"\S")

        self.assertIsNone(browse(self.temp.anchor)["parent"])
        self.assertEqual(browse("")["path"], str((self.comfy / "output").resolve()))
        for path in (str(pics / "missing"), "pics"):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, r"\S"):
                browse(path)


if __name__ == "__main__":
    unittest.main()
