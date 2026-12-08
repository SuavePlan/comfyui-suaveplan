import base64
import unittest

from nacl.exceptions import CryptoError
from nacl.public import PrivateKey

from sealed_samples import info, sealed, sealed_format1
from temp_keys import TempKeysTest
from suaveplan.sealed_images import sealed_file, sealed_keys


def b64(key):
    return base64.b64encode(bytes(key)).decode()


class SealedKeysTest(TempKeysTest):
    def stored(self):
        return {path.name: path.read_text() for path in self.keys.glob("*.key")}

    def test_opens_a_file_of_either_format_while_unlocked(self):
        sealed_keys.generate_keys("pw")
        for data in (sealed(b"picture"), sealed_format1(b"picture")):
            with self.assertRaisesRegex(RuntimeError, "locked"):
                sealed_keys.open_file(sealed_file.parse(data))

        sealed_keys.unlock("pw")

        for data in (sealed(b"picture"), sealed_format1(b"picture")):
            self.assertEqual(sealed_keys.open_file(sealed_file.parse(data)), b"picture")

    def test_opens_the_info_and_thumbnail_while_unlocked(self):
        sealed_keys.generate_keys("pw")
        parsed = sealed_file.parse(sealed(b"picture", thumbnail=b"small"))
        for opening in (sealed_keys.open_info, sealed_keys.open_thumbnail):
            with self.assertRaises(sealed_keys.Locked):
                opening(parsed)

        sealed_keys.unlock("pw")

        self.assertEqual(sealed_keys.open_info(parsed), info())
        self.assertEqual(sealed_keys.open_thumbnail(parsed), b"small")

    def test_a_file_of_another_key_says_so(self):
        sealed_keys.generate_keys("pw")
        sealed_keys.unlock("pw")
        other = sealed_file.seal_file(bytes(PrivateKey.generate().public_key), b"picture", info())

        with self.assertRaisesRegex(ValueError, "another key"):
            sealed_keys.open_file(sealed_file.parse(other))

    def test_wrong_password_stays_locked(self):
        sealed_keys.generate_keys("correct horse")
        with self.assertRaises(CryptoError):
            sealed_keys.unlock("wrong")
        self.assertFalse(sealed_keys.is_unlocked())

    def test_lock_forgets_the_key(self):
        sealed_keys.generate_keys("pw")
        parsed = sealed_file.parse(sealed(b"picture"))
        sealed_keys.unlock("pw")

        sealed_keys.lock()

        with self.assertRaisesRegex(RuntimeError, "locked"):
            sealed_keys.open_file(parsed)

    def test_whatever_holds_something_from_the_key_is_told_when_it_locks(self):
        sealed_keys.generate_keys("pw")
        sealed_keys.set_lock_after("5")
        sealed_keys.unlock("pw")
        calls = []

        def dropped():
            calls.append("dropped")
        sealed_keys.when_locked.append(dropped)
        self.addCleanup(sealed_keys.when_locked.remove, dropped)

        sealed_keys.lock()
        self.assertEqual(calls, ["dropped"])

        sealed_keys.unlock("pw")
        sealed_keys.unlocked_at -= 301
        self.assertFalse(sealed_keys.is_unlocked())
        self.assertEqual(calls, ["dropped", "dropped"])

    def test_missing_key_says_how_to_make_one(self):
        with self.assertRaisesRegex(FileNotFoundError, "key button"):
            sealed_keys.public_key_bytes()

    def test_the_public_key_as_bytes(self):
        key = PrivateKey(base64.b64decode(sealed_keys.generate_keys("pw")))

        self.assertEqual(sealed_keys.public_key_bytes(), bytes(key.public_key))

    def test_the_public_key_of_the_unlocked_key(self):
        key = PrivateKey(base64.b64decode(sealed_keys.generate_keys("pw")))
        with self.assertRaisesRegex(RuntimeError, "locked"):
            sealed_keys.unlocked_public_key()

        sealed_keys.unlock("pw")

        self.assertEqual(sealed_keys.unlocked_public_key(), bytes(key.public_key))

    def test_generate_returns_the_private_key_and_stores_it_locked(self):
        key = PrivateKey(base64.b64decode(sealed_keys.generate_keys("pw")))

        self.assertNotIn(bytes(key), base64.b64decode((self.keys / "private.key").read_text()))
        self.assertEqual(sealed_keys.public_key(), b64(key.public_key))
        self.assertEqual(bytes(sealed_keys.private_key("pw")), bytes(key))

    def test_a_new_private_key_needs_a_new_password(self):
        with self.assertRaisesRegex(ValueError, "password"):
            sealed_keys.generate_keys("")
        with self.assertRaisesRegex(ValueError, "password"):
            sealed_keys.save_keys(private_text=b64(PrivateKey.generate()))
        self.assertEqual(self.stored(), {})

    def test_changing_stored_keys_needs_the_password(self):
        sealed_keys.generate_keys("pw")
        before = self.stored()
        other = b64(PrivateKey.generate().public_key)
        for change in (lambda password: sealed_keys.generate_keys("new", password),
                       lambda password: sealed_keys.save_keys(public_text=other, password=password),
                       lambda password: sealed_keys.clear_key("public", password),
                       lambda password: sealed_keys.clear_key("private", password)):
            for password in ("", "wrong"):
                with self.assertRaises(CryptoError):
                    change(password)
        self.assertEqual(self.stored(), before)

    def test_saving_a_private_key_fills_in_its_public_key(self):
        sealed_keys.generate_keys("old")
        key = PrivateKey.generate()

        # the public key box still shows what was there, and the pasted key is broken over two lines
        warning = sealed_keys.save_keys(public_text=sealed_keys.public_key(), private_text=b64(key)[:20] + "\n" + b64(key)[20:],
                                        new_password="pw", password="old")

        self.assertEqual((warning, sealed_keys.public_key()), ("", b64(key.public_key)))
        self.assertNotIn(bytes(key), base64.b64decode((self.keys / "private.key").read_text()))
        sealed_keys.unlock("pw")
        sealed_elsewhere = sealed_file.seal_file(bytes(key.public_key), b"from another machine", info())
        self.assertEqual(sealed_keys.open_file(sealed_file.parse(sealed_elsewhere)), b"from another machine")

    def test_a_different_public_key_is_kept_with_a_warning(self):
        sealed_keys.generate_keys("pw")
        other = b64(PrivateKey.generate().public_key)

        warning = sealed_keys.save_keys(public_text=other, password="pw")

        self.assertIn("does not belong", warning)
        self.assertEqual(sealed_keys.public_key(), other)

    def test_an_empty_public_key_box_is_filled_from_the_private_key(self):
        sealed_keys.generate_keys("pw")
        public = sealed_keys.public_key()
        sealed_keys.clear_key("public", "pw")
        self.assertEqual(sealed_keys.public_key(), "")

        sealed_keys.save_keys(password="pw")

        self.assertEqual(sealed_keys.public_key(), public)

    def test_a_new_password_alone_changes_the_password(self):
        sealed_keys.generate_keys("old")

        sealed_keys.save_keys(public_text=sealed_keys.public_key(), new_password="new", password="old")

        with self.assertRaises(CryptoError):
            sealed_keys.unlock("old")
        sealed_keys.unlock("new")

    def test_a_public_key_alone_needs_no_password(self):
        other = b64(PrivateKey.generate().public_key)
        sealed_keys.save_keys(public_text=other)
        self.assertEqual(self.stored(), {"public.key": other})
        with self.assertRaisesRegex(ValueError, "no private key"):
            sealed_keys.save_keys(public_text=other, new_password="pw")

        sealed_keys.clear_key("public")

        self.assertEqual(self.stored(), {})

    def test_refuses_what_is_not_a_key(self):
        sealed_keys.generate_keys("pw")
        before = self.stored()
        for changes, kind in (({"public_text": "hello"}, "public key"),
                              ({"public_text": base64.b64encode(b"short").decode()}, "public key"),
                              ({"private_text": "not base64 !", "new_password": "new"}, "private key")):
            with self.assertRaisesRegex(ValueError, kind):
                sealed_keys.save_keys(password="pw", **changes)
        self.assertEqual(self.stored(), before)

    def test_replacing_or_clearing_the_private_key_locks(self):
        sealed_keys.generate_keys("pw")
        for change in (lambda: sealed_keys.generate_keys("pw", "pw"), lambda: sealed_keys.clear_key("private", "pw")):
            sealed_keys.unlock("pw")
            change()
            self.assertFalse(sealed_keys.is_unlocked())
        # clearing the private key leaves encryption on
        self.assertEqual(list(self.stored()), ["public.key"])

    def test_locks_after_the_chosen_minutes(self):
        sealed_keys.generate_keys("pw")
        sealed_keys.set_lock_after("5")
        sealed_keys.unlock("pw")
        sealed_keys.unlocked_at -= 299
        self.assertTrue(sealed_keys.is_unlocked())

        sealed_keys.unlocked_at -= 2

        with self.assertRaisesRegex(RuntimeError, "locked"):
            sealed_keys.unlocked_public_key()
        self.assertFalse(sealed_keys.is_unlocked())

    def test_on_restart_never_runs_out(self):
        sealed_keys.generate_keys("pw")
        self.assertEqual(sealed_keys.lock_after(), "restart")
        sealed_keys.unlock("pw")

        sealed_keys.unlocked_at -= 10 ** 9

        self.assertTrue(sealed_keys.is_unlocked())

    def test_keeps_only_the_offered_lock_times(self):
        with self.assertRaises(ValueError):
            sealed_keys.set_lock_after("7")
        sealed_keys.set_lock_after("tabs")
        self.assertEqual(sealed_keys.lock_after(), "tabs")


if __name__ == "__main__":
    unittest.main()
