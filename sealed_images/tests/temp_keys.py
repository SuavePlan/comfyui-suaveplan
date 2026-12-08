import os
import tempfile
import unittest
from pathlib import Path

import load_pack  # noqa: F401
import folder_paths
from suaveplan.sealed_images import sealed_keys


class TempKeysTest(unittest.TestCase):
    """Points ComfyUI's user directory at a throwaway folder and leaves the key locked afterwards."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(folder_paths.set_user_directory, folder_paths.get_user_directory())
        self.addCleanup(sealed_keys.lock)
        folder_paths.set_user_directory(temp.name)
        self.temp = Path(temp.name)
        self.keys = self.temp / "__suaveplan"


def link_folder(target, link):
    if os.name == "nt":
        # a junction needs no administrator rights, unlike a symbolic link
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link)
