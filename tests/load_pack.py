import sys
import types
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
sys.path.append(str(PACK.parents[1]))

from comfy.cli_args import args  # noqa: E402

# the tests need no GPU, and must not take memory from a running ComfyUI
args.cpu = True

# the pack folder has a hyphen in its name, so it is registered under an importable one
suaveplan = types.ModuleType("suaveplan")
suaveplan.__path__ = [str(PACK)]
sys.modules["suaveplan"] = suaveplan
