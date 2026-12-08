import json
import os
import tempfile
import unittest
from io import BytesIO

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo

import load_pack  # noqa: F401
from sealed_samples import copied, format1, opened
from suaveplan.sealed_images.image_formats import encode, is_sealed, pack_noise, read_metadata, read_noise_start, unpack_noise

PNG = {"format": "png", "compress_level": 4}
WEBP = {"format": "webp", "lossless": False, "quality": 90, "method": 4}
JPG = {"format": "jpg", "quality": 95, "progressive": False}
FORMATS = (PNG, WEBP, JPG)
METADATA = {"prompt": json.dumps({"1": "the graph"}), "workflow": json.dumps({"id": 7, "text": "a: b"})}
NOISE = Image.fromarray(np.random.default_rng(1).integers(0, 255, (32, 48, 3), dtype=np.uint8))


class ImageFormatsTest(unittest.TestCase):
    def test_each_format_carries_the_workflow(self):
        for options, kind in zip(FORMATS, ("PNG", "WEBP", "JPEG")):
            data = encode(NOISE, options, METADATA)
            self.assertEqual((opened(data).format, opened(data).size), (kind, (48, 32)))
            self.assertEqual(read_metadata(data), METADATA, kind)

    def test_a_large_workflow_fits_in_each_format(self):
        large = {"workflow": json.dumps({"text": "x" * 200_000})}
        for options in FORMATS:
            self.assertEqual(read_metadata(encode(NOISE, options, large)), large, options["format"])

    def test_without_metadata(self):
        for options in FORMATS:
            self.assertEqual(read_metadata(encode(NOISE, options, {})), {}, options["format"])

    def test_webp_is_laid_out_as_comfyui_reads_it(self):
        exif = opened(encode(NOISE, WEBP, METADATA)).getexif()
        self.assertEqual(exif[0x0110], "prompt:" + METADATA["prompt"])
        self.assertEqual(exif[0x010F], "workflow:" + METADATA["workflow"])

    def test_webp_options(self):
        lossless = encode(NOISE, {**WEBP, "lossless": True}, {})
        np.testing.assert_array_equal(np.asarray(opened(lossless).convert("RGB")), np.asarray(NOISE))
        self.assertLess(len(encode(NOISE, {**WEBP, "quality": 10}, {})), len(encode(NOISE, WEBP, {})))

    def test_png_compression_level(self):
        flat = Image.new("RGB", (48, 32))
        self.assertLess(len(encode(flat, {**PNG, "compress_level": 9}, {})),
                        len(encode(flat, {**PNG, "compress_level": 0}, {})))

    def test_jpg_options_and_no_transparency(self):
        self.assertTrue(opened(encode(NOISE, {**JPG, "progressive": True}, {})).info.get("progressive"))
        self.assertLess(len(encode(NOISE, {**JPG, "quality": 10}, {})), len(encode(NOISE, JPG, {})))
        self.assertEqual(opened(encode(NOISE.convert("RGBA"), JPG, {})).mode, "RGB")


class NoiseImageTest(unittest.TestCase):
    def test_the_padding_is_noise_too(self):
        padding = opened(pack_noise(bytes(33))).tobytes()[8 + 33:]
        self.assertNotEqual(padding, bytes(len(padding)))

    def test_a_format_2_body_comes_back_with_its_padding(self):
        # 8 bytes of text and three bytes a pixel: 4 bytes of body fill 2 x 2 exactly and 5 need 3 x 3
        for size, side in ((0, 2), (4, 2), (5, 3), (100_000, 183)):
            body = os.urandom(size)
            png = pack_noise(body)
            self.assertEqual((opened(png).format, opened(png).mode, opened(png).size), ("PNG", "RGB", (side, side)))
            version, found = unpack_noise(png)
            self.assertEqual(version, 2)
            self.assertEqual((found[:size], len(found)), (body, side * side * 3 - 8))
        self.assertNotEqual(found[size:], bytes(len(found) - size))

    def test_format_1_comes_back_by_its_length(self):
        data = os.urandom(100)
        self.assertEqual(unpack_noise(format1(data)), (1, data))

    def test_the_start_is_read_without_the_rest(self):
        body = os.urandom(300_000)
        start = read_noise_start(BytesIO(pack_noise(body)))
        # the first image data chunk, which holds 64 KB
        self.assertTrue(60_000 < len(start) <= 65_536)
        self.assertTrue((b"SPSEAL2:" + body).startswith(start))

    def test_the_start_is_read_of_our_own_pictures_only(self):
        other = BytesIO()
        Image.new("RGB", (4, 4)).save(other, "PNG")
        for png in (copied(pack_noise(b"data")), other.getvalue(), b"", b"text"):
            self.assertIsNone(read_noise_start(BytesIO(png)))

    def test_is_marked_right_after_the_header(self):
        # the page reads these bytes of a dropped file to know that it is encrypted
        for png in (format1(b"data"), pack_noise(b"data")):
            self.assertEqual(png[37:41], b"spSl")

    def assert_sealed(self, files, sealed):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "picture.png")
            for number, data in enumerate(files):
                with open(path, "wb") as f:
                    f.write(data)
                self.assertIs(is_sealed(path), sealed, number)

    def test_a_noise_picture_is_sealed_and_other_files_are_not(self):
        self.assert_sealed([format1(b"data"), pack_noise(b"data")], True)
        self.assert_sealed([encode(NOISE, PNG, METADATA), b"x", b""], False)

    def test_a_copy_without_the_marker_is_still_known_and_read(self):
        for size in (0, 5000):
            data = os.urandom(size)
            for mode in ("RGB", "RGBA"):
                for packed in (format1(data), pack_noise(data)):
                    copy = copied(packed, mode)
                    self.assertNotEqual(copy[37:41], b"spSl")
                    self.assert_sealed([copy], True)
                    self.assertEqual(unpack_noise(copy), unpack_noise(packed), mode)

    def test_pictures_that_only_look_like_a_copy_are_not_sealed(self):
        # square noise that does not start as ours does, and copies damaged past reading
        noise = BytesIO()
        Image.frombytes("RGB", (40, 40), os.urandom(40 * 40 * 3)).save(noise, "PNG")
        copy = copied(pack_noise(os.urandom(5000)))
        self.assert_sealed([noise.getvalue(), copy[:40] + bytes(len(copy)), copy[:33] + os.urandom(len(copy)),
                            copy[:-200]], False)

    def test_a_file_larger_than_pillows_limit_reads_back(self):
        self.addCleanup(setattr, Image, "MAX_IMAGE_PIXELS", Image.MAX_IMAGE_PIXELS)
        Image.MAX_IMAGE_PIXELS = 10
        data = os.urandom(1000)
        self.assertEqual(unpack_noise(format1(data)), (1, data))
        self.assertEqual(unpack_noise(pack_noise(data))[1][:1000], data)

    def test_refuses_a_header_claiming_more_pixels_than_the_file_holds(self):
        # marked and headed like ours, but compressed to almost nothing: a decompression bomb
        marker = PngInfo()
        marker.add(b"spSl", b"")
        for header in (b"SPSEAL1:", b"SPSEAL2:"):
            pixels = (header + (5).to_bytes(8, "big")).ljust(3_000_000, b"\0")
            bomb = BytesIO()
            Image.frombytes("RGB", (1000, 1000), pixels).save(bomb, "PNG", pnginfo=marker)
            with self.subTest(header=header), self.assertRaisesRegex(ValueError, "SuavePlan"):
                unpack_noise(bomb.getvalue())

    def test_refuses_a_cut_off_file(self):
        for sealed in (format1(bytes(100)), pack_noise(bytes(100))):
            for end in (30, 41, 45, 60, len(sealed) - 80):
                with self.subTest(end=end), self.assertRaises((ValueError, OSError)):
                    unpack_noise(sealed[:end])

    def test_other_pictures_are_refused(self):
        with self.assertRaisesRegex(ValueError, "SuavePlan"):
            unpack_noise(encode(NOISE, PNG, {}))


if __name__ == "__main__":
    unittest.main()
