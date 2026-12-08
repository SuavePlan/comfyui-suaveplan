import json
import os
import re
import time
import unittest
from datetime import datetime
from io import BytesIO
from unittest import mock

import torch
from nacl.public import PrivateKey
from PIL import Image

from sealed_samples import info, sealed, sealed_format1
from temp_keys import TempKeysTest
import comfy.utils
import folder_paths
from comfy_api.latest import io
from suaveplan.sealed_images import sealed_file, sealed_keys
from suaveplan.sealed_images.image_formats import pack_noise, read_metadata
from suaveplan.sealed_images.sealed_nodes import SuaveplanLoadImage, SuaveplanSaveImage

PNG = {"format": "png", "compress_level": 4}
LOSSY_WEBP = {"format": "webp", "lossless": False, "quality": 90, "method": 4}
LOSSLESS_WEBP = {**LOSSY_WEBP, "lossless": True}
JPG = {"format": "jpg", "quality": 95, "progressive": False}


class SealedNodesTest(TempKeysTest):
    def setUp(self):
        super().setUp()
        self.addCleanup(folder_paths.set_input_directory, folder_paths.get_input_directory())
        self.addCleanup(folder_paths.set_output_directory, folder_paths.get_output_directory())
        self.input, self.output = self.temp / "input", self.temp / "output"
        self.input.mkdir()
        self.output.mkdir()
        folder_paths.set_input_directory(str(self.input))
        folder_paths.set_output_directory(str(self.output))
        self.addCleanup(folder_paths.set_temp_directory, folder_paths.get_temp_directory())
        folder_paths.set_temp_directory(str(self.temp / "temp"))
        # the pictures shown on running nodes
        self.previews = []
        self.addCleanup(comfy.utils.set_progress_bar_global_hook, comfy.utils.PROGRESS_BAR_HOOK)
        comfy.utils.set_progress_bar_global_hook(
            lambda value, total, preview, node_id=None: self.previews.append(preview))
        sealed_keys.generate_keys("pw")

    def save(self, images, format=PNG, filename_prefix="shot", inputs=None, names="", hide_file_names=False, **more):
        node = SuaveplanSaveImage.PREPARE_CLASS_CLONE({"hidden_inputs": {
            io.Hidden.prompt: {"1": "the graph"}, io.Hidden.extra_pnginfo: {"workflow": {"id": 7}}}})
        result = node.execute(images=images, filename_prefix=filename_prefix, format=format, inputs=inputs or {},
                              names=names, hide_file_names=hide_file_names, **more)
        self.assertIsNone(result.ui)
        return sorted(path.relative_to(self.output).as_posix() for path in self.output.rglob("*") if path.is_file())

    def save_to_input(self, images, format=PNG):
        name = self.save(images, format)[-1]
        os.replace(self.output / name, self.input / name)
        return name

    def test_saves_noise_pictures_holding_the_encrypted_png_while_locked(self):
        files = self.save(torch.zeros(2, 8, 6, 3))

        self.assertEqual(files, ["shot_00001_.png", "shot_00002_.png"])
        data = (self.output / files[0]).read_bytes()
        noise = Image.open(BytesIO(data))
        self.assertEqual((noise.format, noise.width, noise.text), ("PNG", noise.height, {}))
        self.assertNotIn(b"the graph", data)
        sealed_keys.unlock("pw")
        png = Image.open(BytesIO(sealed_keys.open_file(sealed_file.parse(data))))
        self.assertEqual((png.format, png.size), ("PNG", (6, 8)))
        self.assertEqual((json.loads(png.text["prompt"]), json.loads(png.text["workflow"])),
                         ({"1": "the graph"}, {"id": 7}))

    def originals(self):
        """The names kept inside the files that are named by hashes."""
        key = sealed_keys.private_key("pw")
        return sorted(sealed_file.open_info(sealed_file.parse(path.read_bytes()), key).name
                      for path in self.output.glob("*.png") if re.fullmatch(r"[0-9a-f]{32}", path.stem))

    def test_the_file_is_format_2_with_its_info(self):
        key = sealed_keys.private_key("pw")
        for format, extension in ((PNG, "png"), (LOSSY_WEBP, "webp"), (JPG, "jpg")):
            [name] = self.save(torch.zeros(1, 4, 4, 3), format)
            sealed = sealed_file.parse((self.output / name).read_bytes())
            info = sealed_file.open_info(sealed, key)
            self.assertEqual((name, sealed.version, info.name), ("shot_00001_.png", 2, f"shot_00001_.{extension}"))
            self.assertLess(abs(time.time_ns() - info.mtime_ns), 5_000_000_000)
            self.assertEqual(info.atime_ns, info.mtime_ns)
            self.assertEqual(Image.open(BytesIO(sealed_file.open_image(sealed, key))).size, (4, 4))
            (self.output / name).unlink()

    def test_hidden_names(self):
        files = self.save(torch.zeros(2, 8, 6, 3), hide_file_names=True)

        key = sealed_keys.private_key("pw")
        for name in files:
            self.assertRegex(name, r"^[0-9a-f]{32}\.png$")
            info = sealed_file.open_info(sealed_file.parse((self.output / name).read_bytes()), key)
            self.assertEqual(sealed_file.package_name(info.salt, info.name), name)
        self.assertEqual(self.originals(), ["shot_00001_.png", "shot_00002_.png"])
        self.assertFalse(any("shot" in name for name in files))

    def test_numbering_carries_on_across_hidden_files(self):
        self.save(torch.zeros(1, 4, 4, 3), hide_file_names=True)
        self.save(torch.zeros(1, 4, 4, 3), hide_file_names=True)
        self.assertEqual(self.originals(), ["shot_00001_.png", "shot_00002_.png"])

        (self.output / "shot_00005_.png").write_bytes(b"ordinary")
        self.save(torch.zeros(1, 4, 4, 3), hide_file_names=True)

        self.assertEqual(self.originals(), ["shot_00001_.png", "shot_00002_.png", "shot_00006_.png"])
        self.assertNotIn("shot", (self.keys / "numbers.json").read_text())

    def test_a_taken_name_draws_another_salt(self):
        taken = sealed_file.package_name(bytes(16), "shot_00001_.png")
        (self.output / taken).write_bytes(b"taken")
        with mock.patch.object(sealed_file, "new_salt", side_effect=[bytes(16), bytes([1]) * 16]):
            files = self.save(torch.zeros(1, 4, 4, 3), hide_file_names=True)

        self.assertEqual(files, sorted([taken, sealed_file.package_name(bytes([1]) * 16, "shot_00001_.png")]))
        self.assertEqual((self.output / taken).read_bytes(), b"taken")

    def test_a_thumbnail_for_a_large_picture_only(self):
        key = sealed_keys.private_key("pw")
        for shape, size in (((1, 200, 300, 3), (256, 171)), ((1, 6, 8, 3), None)):
            [name] = self.save(torch.zeros(shape), PNG)
            thumbnail = sealed_file.open_thumbnail(sealed_file.parse((self.output / name).read_bytes()), key)
            self.assertEqual(Image.open(BytesIO(thumbnail)).size if size else thumbnail, size or b"")
            (self.output / name).unlink()

    def test_a_hidden_picture_loads(self):
        image = (torch.arange(8 * 6 * 3) % 256).reshape(1, 8, 6, 3) / 255
        [name] = self.save(image, hide_file_names=True)
        os.replace(self.output / name, self.input / name)
        sealed_keys.unlock("pw")

        torch.testing.assert_close(SuaveplanLoadImage.execute(image=name).args[0], image)

    def test_shows_the_picture_without_writing_it_unencrypted(self):
        image = (torch.arange(8 * 6 * 3) % 256).reshape(1, 8, 6, 3) / 255

        self.save(image, LOSSY_WEBP)

        [(kind, picture, max_size)] = self.previews
        self.assertEqual((kind, picture.size, max_size), ("PNG", (6, 8), None))
        # the picture as generated, not as the lossy format will store it
        self.assertEqual(picture.tobytes(), bytes(range(8 * 6 * 3)))
        self.assertFalse((self.temp / "temp").exists())

    def test_a_batch_is_shown_as_one_grid(self):
        images = torch.stack([torch.full((8, 6, 3), value) for value in (0.2, 0.4, 0.6)])

        self.save(images)

        [(_, sheet, _)] = self.previews
        self.assertEqual(sheet.size, (12, 16))
        self.assertEqual([sheet.getpixel(corner)[0] for corner in ((0, 0), (6, 0), (0, 8), (6, 8))], [51, 102, 153, 0])

    def test_a_large_batch_is_shown_scaled_down(self):
        self.save(torch.zeros(2, 100, 3000, 3))

        [(_, sheet, _)] = self.previews
        self.assertEqual(sheet.size, (4096, 68))

    def test_the_preview_can_be_turned_off(self):
        self.save(torch.zeros(1, 4, 4, 3), preview=False)

        self.assertEqual(self.previews, [])

    def test_numbering_carries_on(self):
        self.save(torch.zeros(1, 4, 4, 3))
        self.assertEqual(self.save(torch.zeros(1, 4, 4, 3)), ["shot_00001_.png", "shot_00002_.png"])

    def test_an_ordinary_picture_of_the_same_name_is_kept(self):
        (self.output / "shot_00001_.png").write_bytes(b"ordinary")
        self.assertEqual(self.save(torch.zeros(1, 4, 4, 3)), ["shot_00001_.png", "shot_00002_.png"])
        self.assertEqual((self.output / "shot_00001_.png").read_bytes(), b"ordinary")

    def test_loads_the_saved_pixels(self):
        image = (torch.arange(8 * 6 * 3) % 256).reshape(1, 8, 6, 3) / 255
        name = self.save_to_input(image)
        sealed_keys.unlock("pw")

        loaded, mask = SuaveplanLoadImage.execute(image=name).args

        torch.testing.assert_close(loaded, image)
        # the standard loader's mask for a picture without transparency
        torch.testing.assert_close(mask, torch.zeros(1, 64, 64))

    def test_loads_a_copy_of_an_encrypted_picture(self):
        # copied as a picture rather than as a file, and pasted back: saved afresh without the marker
        image = (torch.arange(8 * 6 * 3) % 256).reshape(1, 8, 6, 3) / 255
        name = self.save_to_input(image)
        Image.open(self.input / name).convert("RGBA").save(self.input / "image.png")
        sealed_keys.unlock("pw")

        loaded, _ = SuaveplanLoadImage.execute(image="image.png").args

        torch.testing.assert_close(loaded, image)

    def test_transparency_becomes_the_mask(self):
        image = torch.ones(1, 4, 4, 4)
        image[0, 0, 0, 3] = 0
        name = self.save_to_input(image)
        sealed_keys.unlock("pw")

        loaded, mask = SuaveplanLoadImage.execute(image=name).args

        self.assertEqual(loaded.shape, (1, 4, 4, 3))
        self.assertEqual((mask.shape, mask[0, 0, 0].item(), mask[0, 1, 1].item()), ((1, 4, 4), 1.0, 0.0))

    def test_saves_and_loads_each_format(self):
        sealed_keys.unlock("pw")
        image = torch.tensor([0.2, 0.4, 0.8]).expand(1, 16, 24, 3)
        for format, kind, tolerance in ((PNG, "PNG", 1 / 255), (LOSSLESS_WEBP, "WEBP", 1 / 255),
                                        (LOSSY_WEBP, "WEBP", 8 / 255), (JPG, "JPEG", 8 / 255)):
            name = self.save_to_input(image, format)
            self.assertEqual(name, "shot_00001_.png")
            data = sealed_keys.open_file(sealed_file.parse((self.input / name).read_bytes()))
            self.assertEqual(Image.open(BytesIO(data)).format, kind)
            self.assertEqual(read_metadata(data),
                             {"prompt": '{"1": "the graph"}', "workflow": '{"id": 7}'}, format["format"])
            loaded = SuaveplanLoadImage.execute(image=name).args[0]
            self.assertEqual(loaded.shape, (1, 16, 24, 3), format["format"])
            torch.testing.assert_close(loaded, image, atol=tolerance, rtol=0)
            (self.input / name).unlink()

    def test_defaults(self):
        inputs = SuaveplanSaveImage.INPUT_TYPES()["required"]
        self.assertEqual(inputs["filename_prefix"][1]["default"], "{{YYYY-MM-dd}}/ComfyUI_")
        self.assertEqual([option["key"] for option in inputs["format"][1]["options"]], ["webp", "png", "jpg"])
        optional = SuaveplanSaveImage.INPUT_TYPES()["optional"]
        # last, so that the values saved in earlier workflows stay where they were
        self.assertEqual(list(optional), ["names", "preview", "hide_file_names"])
        self.assertIs(optional["preview"][1]["default"], True)
        self.assertIs(optional["hide_file_names"][1]["default"], True)

    def test_filename_takes_connected_values_and_dates(self):
        files = self.save(torch.zeros(1, 4, 4, 3), filename_prefix="{{YYYY}}/{{l.country}}_",
                          inputs={"value0": {"country": "Japan"}}, names='{"value0": "l"}')
        self.assertEqual(files, [f"{datetime.now().year}/Japan_00001_.png"])

    def test_nothing_is_written_without_a_public_key(self):
        (self.keys / "public.key").unlink()
        with self.assertRaisesRegex(FileNotFoundError, "public.key"):
            self.save(torch.zeros(1, 4, 4, 3), filename_prefix="folder/shot")
        self.assertEqual(os.listdir(self.output), [])

    def test_loads_a_file_of_either_format(self):
        plain = BytesIO()
        Image.new("RGB", (6, 8), (255, 0, 51)).save(plain, "PNG")
        sealed_keys.unlock("pw")
        for name, data in (("new.png", sealed(plain.getvalue())), ("old.png", sealed_format1(plain.getvalue()))):
            (self.input / name).write_bytes(data)
            self.assertEqual(SuaveplanLoadImage.execute(image=name).args[0].shape, (1, 8, 6, 3), name)

    def test_a_file_of_another_key_says_so(self):
        other = sealed_file.seal_file(bytes(PrivateKey.generate().public_key), b"picture", info())
        (self.input / "other.png").write_bytes(other)
        sealed_keys.unlock("pw")

        with self.assertRaisesRegex(ValueError, "another key"):
            SuaveplanLoadImage.execute(image="other.png")

    def test_loading_while_locked_says_so(self):
        name = self.save_to_input(torch.zeros(1, 4, 4, 3))
        with self.assertRaisesRegex(RuntimeError, "locked"):
            SuaveplanLoadImage.execute(image=name)

    def test_locking_makes_the_loader_run_again(self):
        # otherwise ComfyUI would hand out the cached picture after the key is locked
        name = self.save_to_input(torch.zeros(1, 4, 4, 3))
        sealed_keys.unlock("pw")
        while_unlocked = SuaveplanLoadImage.fingerprint_inputs(image=name)

        sealed_keys.lock()

        self.assertNotEqual(SuaveplanLoadImage.fingerprint_inputs(image=name), while_unlocked)

    def test_lists_pictures_and_encrypted_files(self):
        (self.input / "a.png").write_bytes(pack_noise(b"x"))
        Image.new("RGB", (4, 4)).save(self.input / "b.jpg")
        (self.input / "renamed").write_bytes(pack_noise(b"x"))
        (self.input / "notes.txt").write_bytes(b"x")
        (self.input / "folder").mkdir()

        options = SuaveplanLoadImage.INPUT_TYPES()["required"]["image"][1]

        self.assertEqual((options["options"], options["image_upload"]), (["a.png", "b.jpg", "renamed"], True))

    def test_loads_an_ordinary_picture_while_locked(self):
        picture = Image.new("RGBA", (6, 8), (255, 0, 51, 255))
        picture.putpixel((0, 0), (0, 0, 0, 0))
        picture.save(self.input / "plain.png")

        loaded, mask = SuaveplanLoadImage.execute(image="plain.png").args

        self.assertEqual(loaded.shape, (1, 8, 6, 3))
        torch.testing.assert_close(loaded[0, 1, 1], torch.tensor([1.0, 0.0, 0.2]))
        self.assertEqual((mask[0, 0, 0].item(), mask[0, 1, 1].item()), (1.0, 0.0))
        # ComfyUI draws an ordinary picture in the box itself
        self.assertEqual(self.previews, [])

    def test_shows_the_decrypted_picture_on_the_loader_when_it_runs(self):
        name = self.save_to_input((torch.arange(8 * 6 * 3) % 256).reshape(1, 8, 6, 3) / 255)
        self.previews.clear()
        sealed_keys.unlock("pw")

        SuaveplanLoadImage.execute(image=name)

        [(kind, picture, _)] = self.previews
        self.assertEqual((kind, picture.size), ("PNG", (6, 8)))
        self.assertEqual(picture.convert("RGB").tobytes(), bytes(range(8 * 6 * 3)))
        self.assertFalse((self.temp / "temp").exists())

    def test_locking_does_not_rerun_an_ordinary_picture(self):
        Image.new("RGB", (4, 4)).save(self.input / "plain.png")
        while_locked = SuaveplanLoadImage.fingerprint_inputs(image="plain.png")

        sealed_keys.unlock("pw")

        self.assertEqual(SuaveplanLoadImage.fingerprint_inputs(image="plain.png"), while_locked)

    def test_refuses_files_outside_the_input_folder(self):
        (self.temp / "outside.png").write_bytes(b"x")
        (self.input / "inside.png").write_bytes(b"x")
        self.assertIs(SuaveplanLoadImage.validate_inputs(image="inside.png"), True)
        self.assertIsInstance(SuaveplanLoadImage.validate_inputs(image="../outside.png"), str)
        self.assertIsInstance(SuaveplanLoadImage.validate_inputs(image="missing.png"), str)


if __name__ == "__main__":
    unittest.main()
