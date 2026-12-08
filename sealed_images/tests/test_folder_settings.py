import json
import unittest

from temp_keys import TempKeysTest
from suaveplan.sealed_images.folder_settings import DEFAULT_TYPES, NEVER, clean_types, get_settings, set_settings


class FolderSettingsTest(TempKeysTest):
    def test_cleans_the_list(self):
        self.assertEqual(clean_types(" PNG, .Webp ,jpg,png"), ["png", "webp", "jpg"])

    def test_refuses_what_is_not_an_extension(self):
        for text in ("*", "a/b", "a\\b", "png;gif", "", " , "):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, r"\S"):
                clean_types(text)

    def test_the_never_list_wins(self):
        for name in NEVER:
            for typed in (name, f".{name.upper()}"):
                with self.subTest(typed=typed), self.assertRaisesRegex(ValueError, name):
                    clean_types(f"png,{typed}")

    def test_defaults(self):
        self.assertEqual(get_settings(), {"types": DEFAULT_TYPES.split(","), "max_mb": 500, "hide_names": True})
        self.assertFalse({"latent", "safetensors"} & set(get_settings()["types"]))

    def test_set_keeps_what_it_is_not_given(self):
        set_settings(types="png,gif")
        set_settings(max_mb=20, hide_names=False)

        self.assertEqual(get_settings(), {"types": ["png", "gif"], "max_mb": 20, "hide_names": False})
        self.assertTrue((self.keys / "folder_settings.json").is_file())

    def test_refuses_a_bad_size(self):
        set_settings(max_mb=20)
        for size in (0, -5):
            with self.subTest(size=size), self.assertRaises(ValueError):
                set_settings(max_mb=size)
        self.assertEqual(get_settings()["max_mb"], 20)

    def test_a_list_edited_by_hand_is_checked_again(self):
        self.keys.mkdir()
        (self.keys / "folder_settings.json").write_text(json.dumps({"types": ["png", "exe"]}))

        with self.assertRaisesRegex(ValueError, "exe"):
            get_settings()


if __name__ == "__main__":
    unittest.main()
