import hashlib
import os
import tempfile
import unittest
from io import BytesIO
from unittest import mock

from nacl.exceptions import CryptoError
from nacl.public import PrivateKey, SealedBox
from PIL import Image

from sealed_samples import copied, format1
from suaveplan.sealed_images import image_formats, sealed_file
from suaveplan.sealed_images.sealed_file import HEADER, Info, WrongKey

KEY = PrivateKey.generate()
PUBLIC = bytes(KEY.public_key)
OTHER = PrivateKey.generate()
INFO = Info("Ångström_日本_00001_.webp", 5, 6, bytes(range(16)))


class SealedFileTest(unittest.TestCase):
    def test_header_test_vector(self):
        # kept so that another reader can match it
        self.assertEqual(HEADER.pack(b"0123456789abcdef", 2096, 7, 9).hex(),
                         "3031323334353637383961626364656600000830000000070000000000000009")

    def test_round_trip(self):
        png = sealed_file.seal_file(PUBLIC, b"the picture", INFO, b"the thumbnail")
        self.assertEqual(png[37:41], b"spSl")
        self.assertTrue(Image.open(BytesIO(png)).tobytes().startswith(b"SPSEAL2:"))
        sealed = sealed_file.parse(png)
        self.assertEqual(sealed.version, 2)
        self.assertEqual(sealed_file.open_image(sealed, KEY), b"the picture")
        self.assertEqual(sealed_file.open_thumbnail(sealed, KEY), b"the thumbnail")
        self.assertEqual(sealed_file.open_info(sealed, KEY), INFO)

    def test_without_a_thumbnail(self):
        sealed = sealed_file.parse(sealed_file.seal_file(PUBLIC, b"the picture", INFO))
        self.assertEqual(sealed.thumbnail, b"")
        self.assertEqual(sealed_file.open_thumbnail(sealed, KEY), b"")
        self.assertEqual(sealed_file.open_image(sealed, KEY), b"the picture")

    def test_the_sealed_info_has_a_fixed_size(self):
        sizes = {len(sealed_file.parse(sealed_file.seal_file(PUBLIC, b"x", Info(name, 1, 2, bytes(16)))).info)
                 for name in ("a", "b" * 700)}
        self.assertEqual(sizes, {2096})

    def test_a_name_too_long_is_refused(self):
        with self.assertRaisesRegex(ValueError, "name"):
            sealed_file.seal_file(PUBLIC, b"x", Info("a" * 2100, 1, 2, bytes(16)))

    def test_key_tag(self):
        mine = sealed_file.parse(sealed_file.seal_file(PUBLIC, b"x", INFO))
        again = sealed_file.parse(sealed_file.seal_file(PUBLIC, b"x", INFO))
        self.assertEqual(sealed_file.key_state(mine, PUBLIC), "mine")
        self.assertEqual(sealed_file.key_state(mine, bytes(OTHER.public_key)), "other")
        self.assertEqual(sealed_file.key_state(sealed_file.parse(format1(SealedBox(KEY.public_key).encrypt(b"x"))), PUBLIC), "old")
        self.assertNotEqual(mine.tag, again.tag)
        for sealed in (mine, again):
            self.assertEqual(sealed.tag[8:], hashlib.sha256(sealed.tag[:8] + PUBLIC).digest()[:8])

    def test_package_name(self):
        salt = bytes(range(16))
        name = sealed_file.package_name(salt, "Ångström.webp")
        self.assertRegex(name, r"^[0-9a-f]{32}\.png$")
        self.assertEqual(name, hashlib.sha256(salt + "Ångström.webp".encode()).hexdigest()[:32] + ".png")
        self.assertNotEqual(name, sealed_file.package_name(bytes(16), "Ångström.webp"))
        self.assertEqual(name, sealed_file.package_name(salt, "Ångström.webp"))

    def test_new_salts_differ(self):
        self.assertEqual(len(sealed_file.new_salt()), 16)
        self.assertNotEqual(sealed_file.new_salt(), sealed_file.new_salt())

    def test_reads_format_1(self):
        sealed = sealed_file.parse(format1(SealedBox(KEY.public_key).encrypt(b"old")))
        self.assertEqual((sealed.version, sealed.tag), (1, None))
        self.assertEqual(sealed_file.open_image(sealed, KEY), b"old")
        self.assertEqual(sealed_file.open_thumbnail(sealed, KEY), b"")
        with self.assertRaises(ValueError):
            sealed_file.open_info(sealed, KEY)

    def test_the_wrong_key(self):
        sealed = sealed_file.parse(sealed_file.seal_file(PUBLIC, b"x", INFO, b"thumbnail"))
        for opener in (sealed_file.open_image, sealed_file.open_info, sealed_file.open_thumbnail):
            with self.subTest(opener=opener.__name__), self.assertRaisesRegex(WrongKey, "another key"):
                opener(sealed, OTHER)
        old = sealed_file.parse(format1(SealedBox(KEY.public_key).encrypt(b"x")))
        with self.assertRaises(CryptoError):
            sealed_file.open_image(old, OTHER)

    def test_damage_is_not_the_wrong_key(self):
        sealed = sealed_file.parse(sealed_file.seal_file(PUBLIC, b"picture", INFO))
        flipped = sealed._replace(image=sealed.image[:-1] + bytes([sealed.image[-1] ^ 1]))
        with self.assertRaises(CryptoError):
            sealed_file.open_image(flipped, KEY)

    def test_refuses_what_claims_more_than_it_holds(self):
        tag = sealed_file.key_tag(PUBLIC)
        for body in (b"short", HEADER.pack(tag, 10 ** 9, 0, 0), HEADER.pack(tag, 2096, 0, 10 ** 9)):
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, "SuavePlan"):
                sealed_file.parse(image_formats.pack_noise(body))

    def test_refuses_other_pictures(self):
        other = BytesIO()
        Image.new("RGB", (4, 4)).save(other, "PNG")
        with self.assertRaisesRegex(ValueError, "SuavePlan"):
            sealed_file.parse(other.getvalue())

    def test_the_name_does_not_show_in_the_file(self):
        self.assertNotIn(b"holiday", sealed_file.seal_file(PUBLIC, b"x", Info("holiday.webp", 1, 2, bytes(16))))


class CountingFile:
    """A file opened for reading that counts the bytes read from it."""
    count = 0

    def __init__(self, path, mode):
        self.file = open(path, mode)

    def read(self, size=-1):
        data = self.file.read(size)
        CountingFile.count += len(data)
        return data

    def seek(self, offset):
        self.file.seek(offset)

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.file.close()


class ReadHeadTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "sealed.png")

    def head(self, png):
        with open(self.path, "wb") as f:
            f.write(png)
        return sealed_file.read_head(self.path)

    def assert_head_of(self, png, written=None):
        self.assertEqual(self.head(png if written is None else written), sealed_file.parse(png)._replace(image=b""))

    def test_is_the_file_without_its_image(self):
        for thumbnail in (os.urandom(10_000), b""):
            with self.subTest(thumbnail=len(thumbnail)):
                self.assert_head_of(sealed_file.seal_file(PUBLIC, os.urandom(2000), INFO, thumbnail))

    def test_format_1(self):
        # made by hand, with the rows filtered as Pillow chooses them
        self.assert_head_of(format1(SealedBox(KEY.public_key).encrypt(b"old")))
        self.assert_head_of(format1(os.urandom(5000)))

    def test_reads_little_of_a_large_file(self):
        png = sealed_file.seal_file(PUBLIC, os.urandom(3_000_000), INFO, os.urandom(10_000))
        with open(self.path, "wb") as f:
            f.write(png)
        CountingFile.count = 0
        with mock.patch.object(sealed_file, "open", CountingFile, create=True):
            head = sealed_file.read_head(self.path)
        self.assertLess(CountingFile.count, 100_000)
        self.assertEqual(head, sealed_file.parse(png)._replace(image=b""))

    def test_a_thumbnail_past_the_first_chunk_is_read_whole(self):
        self.assert_head_of(sealed_file.seal_file(PUBLIC, b"x", INFO, os.urandom(100_000)))

    def test_a_copy_without_the_marker_is_read_whole(self):
        png = sealed_file.seal_file(PUBLIC, os.urandom(2000), INFO, os.urandom(10_000))
        for mode in ("RGB", "RGBA"):
            self.assert_head_of(png, copied(png, mode))

    def test_refuses_what_is_not_ours(self):
        other = BytesIO()
        Image.new("RGB", (4, 4)).save(other, "PNG")
        for junk in (b"", b"text", os.urandom(300), other.getvalue()):
            with self.subTest(junk=junk[:8]), self.assertRaises((ValueError, OSError)):
                self.head(junk)

    def test_refuses_a_cut_off_file(self):
        png = sealed_file.seal_file(PUBLIC, os.urandom(2000), INFO, os.urandom(10_000))
        for end in (10, 30, 41, 45, 53, 60, 1000, 5000):
            with self.subTest(end=end), self.assertRaises((ValueError, OSError)):
                self.head(png[:end])


if __name__ == "__main__":
    unittest.main()
