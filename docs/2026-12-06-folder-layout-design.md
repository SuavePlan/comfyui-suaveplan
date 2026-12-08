# Folder layout: design

Asked for on 2026-12-06 ("restructure it into subfolders") after the question of whether nodes have to sit in the root of the pack. The restore point before it is the tag `restore-point-2026-12-06`; the work is on the branch `restructure`.

## Layout

One folder per node (or group of files that belong to one node), each with its own `tests/` and, where it has one, `docs/`:

```
comfyui-suaveplan/
  __init__.py          registers every node, serves web/
  requirements.txt
  web/                 all the page code (ComfyUI serves only this one folder)
  docs/                what concerns the whole pack: the first design and plan, this layout
  tests/               load_pack.py, test_pack.py, run_tests.py
  prompt/              Prompt node, templating, and what the other nodes share (SuaveplanPipe, growing inputs)
  debug/               Debug node
  country_locale/      Locale node and its countries
  aspect_ratio/        Any Aspect Ratio node
  random_line/         Random Line node
  concatenate/         Concatenate node
  lora/                Lora Stack and Lora Apply
  sealed_images/       encrypted Load/Save Image, keys, folder sealing, picture formats, file names
```

- `country_locale` is not called `locale` because a folder with that name would hide Python's own `locale` module if the pack folder were ever put on the Python path.
- Other nodes import what they share from `prompt/` (`from ..prompt.prompt_node import SuaveplanPipe`). Nothing else is shared.
- The page code stays flat in `web/`. A node's page file and its page test (`tests/*.test.mjs` in the node's folder) import it by path.
- Older docs (the first plan especially) name files by their old place, as they were when written.

## Running the tests

`python tests/run_tests.py` runs the Python tests of every folder and then the page tests. `python tests/run_tests.py lora random_line` runs only the named folders. Test folders have no `__init__.py`, so plain `unittest discover` from the pack folder does not find them; the runner does, and sets up the same stand-in for the pack that the tests have always used (`tests/load_pack.py`).

## Approaches

- One folder per node, tests and docs inside, page code left in `web/`: chosen. It is what ComfyUI allows: only `web/` is served, and any other folder is plain Python.
- Page code beside its node, with ComfyUI serving the whole pack folder: passed over, because that would put every source file, and the `.git` folder, on the web address of the pack.
- Page code in per-node folders under `web/`: passed over for now. It would mean changing import paths in the page files for no gain.
- Test folders as Python packages, so plain `unittest discover` finds them: passed over. It puts every node folder on the Python path under its own name, and `locale`-style names then clash with the standard library.
