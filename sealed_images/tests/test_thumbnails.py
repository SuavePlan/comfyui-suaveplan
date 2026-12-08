import os
import unittest
import wave
from io import BytesIO

from PIL import Image
from PIL.PngImagePlugin import PngInfo

import load_pack  # noqa: F401
from sealed_samples import opened, turned, video
from suaveplan.sealed_images import thumbnails


def saved(picture, kind, **options):
    data = BytesIO()
    picture.save(data, kind, **options)
    return data.getvalue()


def noise(size, mode="RGB"):
    return Image.frombytes(mode, size, os.urandom(size[0] * size[1] * len(mode)))


class ThumbnailsTest(unittest.TestCase):
    def test_a_large_picture_is_made_small(self):
        picture = noise((512, 256))
        for thumbnail in (thumbnails.from_picture(picture), thumbnails.of(saved(picture, "PNG"))):
            self.assertEqual((opened(thumbnail).format, opened(thumbnail).size), ("WEBP", (256, 128)))
        self.assertEqual(picture.size, (512, 256))

    def test_a_small_picture_has_none(self):
        for size in ((100, 100), (256, 256), (256, 10)):
            self.assertEqual(thumbnails.of(saved(noise(size), "PNG")), b"", size)
            self.assertEqual(thumbnails.from_picture(noise(size)), b"", size)

    def test_it_is_not_enlarged_and_keeps_the_proportions(self):
        self.assertEqual(opened(thumbnails.of(saved(noise((257, 100)), "PNG"))).size, (256, 100))
        self.assertEqual(opened(thumbnails.of(saved(noise((100, 1000)), "PNG"))).size, (26, 256))

    def test_takes_each_format(self):
        picture = noise((512, 256))
        for kind in ("PNG", "JPEG", "WEBP"):
            self.assertEqual(opened(thumbnails.of(saved(picture, kind))).size, (256, 128), kind)

    def test_the_orientation_is_applied(self):
        exif = Image.Exif()
        exif[0x0112] = 6
        thumbnail = thumbnails.of(saved(noise((300, 100)), "JPEG", exif=exif))
        self.assertEqual(opened(thumbnail).size, (85, 256))

    def test_no_metadata_is_kept(self):
        text = PngInfo()
        text.add_text("workflow", '{"secret": 1}')
        exif = Image.Exif()
        exif[0x010F] = "camera"
        for data in (saved(noise((512, 256)), "PNG", pnginfo=text), saved(noise((512, 256)), "JPEG", exif=exif)):
            thumbnail = opened(thumbnails.of(data))
            self.assertEqual(dict(thumbnail.getexif()), {})
            self.assertFalse({"exif", "xmp", "icc_profile", "workflow"} & set(thumbnail.info))

    def test_transparency_is_kept(self):
        thumbnail = opened(thumbnails.of(saved(noise((512, 256), "RGBA"), "PNG")))
        self.assertEqual(thumbnail.mode, "RGBA")

    def test_other_colour_modes_are_made_small(self):
        for mode in ("L", "P", "LA"):
            self.assertEqual(opened(thumbnails.of(saved(noise((512, 256), "RGB").convert(mode), "PNG"))).size, (256, 128), mode)

    def test_a_moving_picture_gives_its_first_frame(self):
        first, second = Image.new("RGB", (400, 100), (255, 0, 0)), Image.new("RGB", (400, 100), (0, 255, 0))
        thumbnail = opened(thumbnails.of(saved(first, "GIF", save_all=True, append_images=[second])))
        self.assertEqual((thumbnail.size, getattr(thumbnail, "n_frames", 1)), ((256, 64), 1))
        red, green, _ = thumbnail.convert("RGB").getpixel((5, 5))
        self.assertGreater(red, green)

    def test_what_is_no_picture_gives_none(self):
        for junk in (b"", b"text", os.urandom(1000), saved(noise((512, 256)), "PNG")[:300]):
            self.assertEqual(thumbnails.of(junk), b"", junk[:8])

    def test_a_picture_too_large_to_open_gives_none(self):
        data = saved(noise((100, 100)), "PNG")
        self.addCleanup(setattr, Image, "MAX_IMAGE_PIXELS", Image.MAX_IMAGE_PIXELS)
        Image.MAX_IMAGE_PIXELS = 10
        self.assertEqual(thumbnails.of(data), b"")

    def test_a_video_gives_its_first_frame(self):
        for container in ("mp4", "mov", "webm", "matroska"):
            thumbnail = opened(thumbnails.of_video(BytesIO(video((512, 256), container))))
            self.assertEqual((thumbnail.format, thumbnail.size), ("WEBP", (256, 128)), container)
            red, green, _ = thumbnail.convert("RGB").getpixel((5, 5))
            self.assertGreater(red, green, container)

    def test_a_small_video_has_one_as_well_and_is_not_enlarged(self):
        self.assertEqual(opened(thumbnails.of_video(BytesIO(video((64, 32))))).size, (64, 32))

    def test_a_video_is_turned_the_way_it_is_shown(self):
        self.assertEqual(opened(thumbnails.of_video(BytesIO(turned(video((512, 256)))))).size, (128, 256))

    def test_what_is_no_video_gives_none(self):
        sound = BytesIO()
        with wave.open(sound, "wb") as output:
            output.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            output.writeframes(bytes(1600))
        for junk in (b"", b"text", os.urandom(1000), video()[:300], sound.getvalue()):
            self.assertEqual(thumbnails.of_video(BytesIO(junk)), b"", junk[:12])

    def test_the_name_says_whether_a_file_is_a_video(self):
        for name in ("clip.mp4", "CLIP.WEBM"):
            self.assertEqual(opened(thumbnails.of_file(video((512, 256)), name)).size, (256, 128), name)
        self.assertEqual(opened(thumbnails.of_file(saved(noise((512, 256)), "PNG"), "a.png")).size, (256, 128))
        self.assertEqual(thumbnails.of_file(video(), "notes.txt"), b"")


if __name__ == "__main__":
    unittest.main()
