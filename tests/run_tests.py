"""Runs the tests of every folder: python tests/run_tests.py [folder ...]

Naming folders (lora, sealed_images, ...) runs only theirs.
"""
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import load_pack  # noqa: E402

folders = [load_pack.PACK / name / "tests" for name in sys.argv[1:]] or [HERE, *sorted(load_pack.PACK.glob("*/tests"))]

suite = unittest.TestSuite()
for folder in folders:
    suite.addTests(unittest.defaultTestLoader.discover(str(folder), top_level_dir=str(folder)))
passed = unittest.TextTestRunner().run(suite).wasSuccessful()

pages = [str(page) for folder in folders for page in sorted(folder.glob("*.test.mjs"))]
if pages:
    passed = subprocess.run(["node", "--test", *pages]).returncode == 0 and passed
sys.exit(not passed)
