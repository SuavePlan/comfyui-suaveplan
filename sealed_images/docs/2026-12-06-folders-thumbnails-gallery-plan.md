# Folders, Hidden Names, Thumbnails and Gallery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Encrypt and decrypt any safe folder with an editable type list, seal files as format 2 (original name and times, key tag, thumbnail, hashed `.png` package name), and show the output folder in a gallery.

**Architecture:** Small server modules beside the existing ones in `sealed_images/` (settings, folder access, sealed file format, prefix reader, thumbnails, gallery), the existing folder job and routes extended, and a page that is pure models (testable with `node --test`) under thin DOM files. Parts 1, 2 and 3 of the spec are built in that order; each task leaves the whole suite green and the pack usable.

**Tech Stack:** Python 3.13 (aiohttp, PyNaCl, Pillow, `struct`, `zlib`), plain ES modules, `unittest`, `node --test`.

**Spec:** `sealed_images/docs/2026-12-06-folders-thumbnails-gallery-design.md` (approved 2026-12-06). Read it first: this plan names files, signatures and tests, and leaves wording, markup and styles to the spec and the builder.

## Global Constraints

- Pack root is `custom_nodes/comfyui-suaveplan`; paths below are relative to it, and tests import the pack as `suaveplan` (`import load_pack` first, as the existing tests do).
- ComfyUI 0.47.2, frontend 1.59.x, Python 3.13. No new dependencies (Pillow, PyNaCl and `av` are already there). No outbound network use.
- **No commit steps.** Nothing is committed unless the user asks (branch `restructure`, still uncommitted).
- Never touch the user's own ComfyUI on port 8188. Live checks use a scratch ComfyUI: `.venv/Scripts/python.exe main.py --port 8199 --cpu --disable-auto-launch --disable-all-custom-nodes --whitelist-custom-nodes comfyui-suaveplan` with its own `--user-directory`, `--input-directory`, `--output-directory`, `--temp-directory` and `--database-url` under the session scratchpad, started with `preview_start`. The browser pane must be visible for rAF; reload old JS with `fetch(url, {cache: 'reload'})` then reload the page.
- Commands, from the pack root (`$PY` is `../../.venv/Scripts/python.exe`):
  - one Python module: `PYTHONPATH=tests $PY -m unittest discover -s sealed_images/tests -p test_x.py`
  - one page test: `node --test sealed_images/tests/x.test.mjs`
  - the whole folder (about 90 s, key generation is slow): `$PY tests/run_tests.py sealed_images`; everything: `$PY tests/run_tests.py`
  - baseline before this plan: 91 Python tests and 10 page tests in `sealed_images`, all green.
- Style: hand-written like the neighbouring files. Imports at module scope, no helper layers, no defensive branches without a real failure, comments only for a non-obvious why. A page file in `web/` runs on every ComfyUI start, so only `registerExtension` may have effects (see `naming.js`).
- Page files are flat in `web/`; tests are in `sealed_images/tests/`.
- Values from the spec, verbatim:
  - Default types `png,jpg,jpeg,webp,gif,svg,mp4,mov,webm,mkv,mp3,wav,flac,opus,ogg,glb`; never-list `safetensors ckpt pt pth bin gguf onnx py pyc js json yaml yml toml ini cfg bat cmd ps1 sh exe dll key db sqlite`; size limit default 500 MB; settings in `user/__suaveplan/folder_settings.json` as `{"types", "max_mb", "hide_names"}` (hide names default on).
  - Format 2 pixels: `SPSEAL2:` | key tag (16) | info length (4) | thumbnail length (4) | image length (8) | sealed info | sealed thumbnail | sealed image | random padding. Lengths big-endian, `HEADER = struct.Struct(">16sIIQ")` after the version text. Format 1 (`SPSEAL1:` | length (8) | ciphertext) stays readable for good.
  - Key tag: random 8-byte salt, then the first 8 bytes of SHA-256(salt + the **public** key bytes).
  - Info (sealed on its own): 2048 bytes before sealing, `struct ">16sqqH"` = salt (16), mtime ns, atime ns, name length, then the UTF-8 name, zero padded. A sealed info is 2096 bytes.
  - Package name: first 32 hex characters of SHA-256(salt + original name UTF-8) + `.png`.
  - Thumbnail: WebP, longest side 256 (`THUMB_SIDE`), never enlarged, orientation applied, quality 80, no metadata; none (length 0) when the picture is already 256 or smaller or cannot be made.
  - Naming rule: a file is renamed only when it is sealed and Hide file names is on; otherwise it keeps the name the prefix box gives it. Save Image writes nothing without a public key (unchanged).

### Routes (made in Task 5, used by Tasks 7, 8, 15 and 17)

| Route | Meaning |
|---|---|
| `GET /suaveplan/folder` | Job state `{action, total, done, failed, running, cancelled, skipped}`. With `?action=&folder=&subfolders=1\|0` it also holds `found: {count, bytes, extensions, over_limit, samples}` (Task 15 adds `other_key`, `old_format`). The count needs the key unlocked (423) and runs off the event loop. |
| `POST /suaveplan/folder` | Start `{action, password, folder?, subfolders?}`; folder defaults to output, subfolders to true. |
| `POST /suaveplan/folder/cancel` | Sets the cancel flag; answers the job state. |
| `GET /suaveplan/folder/browse?path=` | `folder_access.browse(path)`; needs the key unlocked (423). |
| `GET`, `POST /suaveplan/folder/settings` | `folder_settings.get_settings()`; POST takes `{types?, max_mb?, hide_names?}` and answers the cleaned settings or 400 with the reason. |
| `GET /suaveplan/gallery`, `/gallery/thumb`, `/gallery/picture` | Task 17; `path` is relative to output, with `/`. |

## Review Focus

1. A file is never lost: a failure or crash between "write the new file" and "remove the old one" leaves both; a file the private key cannot open is left as it was and no stray package is written (Tasks 4, 14, 15).
2. Decrypt never overwrites another file, including when its own package is the file in the way (Task 14).
3. A folder that must be refused (the install folder or any parent of it, the key folder, models reached through a junction, a drive root, the home folder) is refused when the job starts, not only in Browse (Tasks 2, 5).
4. Every file sealed before (format 1) still opens in Load Image, workflow restore, the folder job and the gallery (Tasks 9, 12, 14, 17).
5. Locking drops names, thumbnails and pictures on the server and in the page, and no original name is in a log line or in a gallery answer while locked (Tasks 14, 17, 18).
6. Hashed names and odd names: very long and non-ASCII names round trip; numbering continues across hashed files, plain files and restored files (Tasks 9, 13, 14).

---

## Part 1: the Folder section

### Task 1: Folder settings and the type list

**Files:** Create `sealed_images/folder_settings.py`; Test `sealed_images/tests/test_folder_settings.py`

**Interfaces:** Produces `DEFAULT_TYPES: str`, `NEVER: frozenset[str]`, `clean_types(text: str) -> list[str]` (ValueError naming the entry), `get_settings() -> dict` (`types: list[str]`, `max_mb: int`, `hide_names: bool`), `set_settings(types: str | None = None, max_mb: int | None = None, hide_names: bool | None = None) -> dict`. The file is written with `sealed_keys.write_whole` into `sealed_keys.key_directory()` (created if missing).

- [ ] **Step 1: Failing tests** (`FolderSettingsTest(TempKeysTest)`)
  - `test_cleans_the_list`: `clean_types(" PNG, .Webp ,jpg,png")` is `["png", "webp", "jpg"]`.
  - `test_refuses_what_is_not_an_extension`: `"*"`, `"a/b"`, `"a\\b"`, `"png;gif"`, `""`, `" , "` each raise ValueError with a message.
  - `test_the_never_list_wins`: every entry of `NEVER` (also typed as `".EXE"`) raises ValueError whose message contains the lower-case name.
  - `test_defaults`: `get_settings()` is `{"types": DEFAULT_TYPES.split(","), "max_mb": 500, "hide_names": True}`; `latent` and `safetensors` are not in the types.
  - `test_set_keeps_what_it_is_not_given`: set types `"png,gif"`, then `max_mb=20, hide_names=False`; `get_settings()` is `{"types": ["png", "gif"], "max_mb": 20, "hide_names": False}` and the JSON file is in `self.keys`.
  - `test_refuses_a_bad_size`: `max_mb` 0 and -5 raise ValueError and change nothing.
  - `test_a_list_edited_by_hand_is_checked_again`: a file holding types `["png", "exe"]` makes `get_settings()` raise ValueError naming `exe`.
- [ ] **Step 2: Run, expect FAIL** (`ModuleNotFoundError: folder_settings`).
- [ ] **Step 3: Implement.** `get_settings` runs the stored types through `clean_types` each time, so a hand-edited list is refused where a job reads it.
- [ ] **Step 4: Run the module, expect OK.**

### Task 2: Folder access: refused folders, browsing, overlap

**Files:** Create `sealed_images/folder_access.py`; Modify `sealed_images/tests/temp_keys.py` (move `link_folder` here from `test_folder_sealing.py`, and import it back); Test `sealed_images/tests/test_folder_access.py`

**Interfaces:** Produces `check_folder(text: str) -> str` (the resolved real path of an existing folder that may be worked on, else ValueError with the reason), `browse(text: str) -> dict` (`{"path", "parent" (None for a root), "folders": [{"name", "refused": reason | None}]}`; blank text means the output folder; sub*folders* only, sorted ignoring case, a folder that is a link or junction listed as refused "A link, not followed"), `overlaps(folder: str, other: str) -> bool` (equal, one holds the other). Consumes `sealed_keys.key_directory()`, `folder_paths`.

Rules (spec, "Refused folders"): refused if the folder is, contains, or lies inside the key folder, `folder_paths.base_path`, `get_user_directory()`, `models_dir` or any folder in `folder_names_and_paths` (this covers `custom_nodes`), an operating-system folder (Windows `%SystemRoot%`, `%ProgramFiles%`, `%ProgramFiles(x86)%`, `%ProgramData%`; elsewhere `/bin /boot /dev /etc /lib /proc /sbin /sys /usr /var`); refused if it is a filesystem root or the user's home folder itself (its subfolders are fine). Exception: ComfyUI's output, input and temp folders and anything inside them. The path is resolved with `os.path.realpath` first, so a junction into models is refused as models. Every reason names what the folder would harm.

- [ ] **Step 1: Failing tests** (`FolderAccessTest(TempKeysTest)`). `TempKeysTest` makes `self.temp` the user folder, so build the install under it and everything else outside it: `comfy/{models/loras/style, custom_nodes, user, output/2026-12-06, input, temp}` under `self.temp`, and `home/Pictures` and `pics` in a second `tempfile.TemporaryDirectory` (`self.outside`). Point `folder_paths.base_path`, `models_dir`, `folder_names_and_paths`, the output/input/temp setters and `os.path.expanduser` (to `self.outside/home`) at them with `mock.patch`, and call `folder_paths.set_user_directory(self.temp/"comfy/user")` (the key folder is then `sealed_keys.key_directory()` under it).
  - `test_refuses`: the key folder, `comfy/user`, `comfy`, `self.temp` (contains the install), `comfy/models/loras/style`, `comfy/custom_nodes`, the home folder, a filesystem root, a file, a missing path, `""`, and a link in `pics` to `comfy/models` (`link_folder`) each raise ValueError; each message is non-empty and differs for keys, install, models and root.
  - `test_allows`: output, `output/2026-12-06`, input, temp (all inside the install), `pics`, `home/Pictures` return their real paths.
  - `test_overlaps`: equal, ancestor and descendant are True, siblings False.
  - `test_browse_lists_only_folders`: files are not listed; names sorted ignoring case; refused ones carry the reason; a link is refused; the parent is given, and None at a root; blank text lists the output folder.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** as above.
- [ ] **Step 4: Run the module, expect OK; run `test_folder_sealing.py` still OK** (it imports `link_folder` from `temp_keys`).

### Task 3: Scanning with types, size limit and subfolders

**Files:** Modify `sealed_images/folder_sealing.py` (replace `files_to_change`), `sealed_images/key_routes.py` (its two calls), `sealed_images/tests/test_folder_sealing.py`, `sealed_images/tests/test_key_routes.py`

**Interfaces:** Produces `ACTIONS = ("encrypt", "decrypt")` and `scan(folder: str, action: str, types: list[str] = (), subfolders: bool = True, max_bytes: int | None = None) -> dict` with `paths` (absolute), `skipped` (`[(relative name with "/", reason)]`), `bytes` (total size of `paths`) and `extensions` (`{"png": 3}`, filled for encrypt only). Unknown action raises ValueError. Encrypt takes unsealed, non-empty files whose lower-case extension after the last dot is in `types` (no extension never matches); one over `max_bytes` goes to `skipped` with reason "over the size limit". Decrypt takes every sealed file and ignores `types` and `max_bytes`. Links and junction folders are never followed (`_is_link`); `subfolders=False` reads direct files only.

- [ ] **Step 1: Failing tests** in `test_folder_sealing.py`: rewrite `candidates()` over `scan(...)["paths"]`, and `change()` to scan with `DEFAULT_TYPES` for encrypt. Existing tests keep their meaning (a file `notes.txt` is now left alone by Encrypt; `a.txt` in the link tests becomes `a.png`). New: `test_types_decide_what_encrypt_takes` (`a.PNG`, `b.webp`, `notes.txt`, `noext` with types `["png","webp"]` take the first two, and `extensions == {"png": 1, "webp": 1}`), `test_the_size_limit_skips_and_lists` (100-byte file, `max_bytes=50`: not in `paths`, in `skipped` as `("big.png", "over the size limit")`, `bytes` excludes it), `test_decrypt_ignores_types_and_limit`, `test_without_subfolders`, `test_an_unknown_action_is_refused`. In `test_key_routes.py` the folder route tests use `a.png`.
- [ ] **Step 2: Run both modules, expect FAIL** (`scan` missing).
- [ ] **Step 3: Implement.** In `key_routes.py` replace the two `files_to_change` calls with `scan(output, action, folder_settings.get_settings()["types"])["paths"]` (the output folder now follows the type list; Task 5 reworks these routes).
- [ ] **Step 4: Run both modules, expect OK.**

### Task 4: Cancel and the action name in the job

**Files:** Modify `sealed_images/folder_sealing.py`, `sealed_images/tests/test_folder_sealing.py`

**Interfaces:** Produces `change_files(folder, paths, action, key, progress)` where `action` is `"encrypt"` or `"decrypt"` (replacing the `encrypt` bool; `_change_file(path, action, key)`), and `progress` has `done`, `failed`, `running`, `cancel` (set by a route) and `cancelled`. After each file, if `progress["cancel"]` is true it stops: `cancelled = True`, `running = False`; the remaining files are untouched.

- [ ] **Step 1: Failing tests:** `change()` builds `{"done": 0, "failed": [], "running": True, "cancel": False, "cancelled": False}`; the existing result assertions gain `"cancel": False, "cancelled": False`. New `test_cancel_stops_after_the_file_in_hand`: patch `folder_sealing._change_file` so the first call sets `progress["cancel"] = True`; with three files, `done == 1`, `cancelled` is True, `running` False, the other two files unchanged.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, expect OK.**

### Task 5: The folder routes

**Files:** Modify `sealed_images/key_routes.py`, `sealed_images/tests/test_key_routes.py`

**Interfaces:** Produces the routes in the table above. Consumes `folder_settings`, `folder_access`, `folder_sealing.scan`/`change_files`. Rules: start checks in this order: the password (`sealed_keys.private_key`), the existing "public key belongs to the private key" check, `check_folder(folder)` (ValueError becomes 400), the settings (`get_settings()`, a refused hand-edited list is 400), a job already running (409), the queue busy (409) **only** when the folder `overlaps` the output or input folder. The job dict is updated with `action, total, done=0, failed=[], running=True, cancel=False, cancelled=False, skipped=["name: reason", ...]` and a thread runs `change_files`. `found.samples` is the first three relative names; `over_limit` the number skipped for size. The count and browse refuse with 423 while locked; a job still asks for the password.

- [ ] **Step 1: Failing tests** (`FolderRoutesTest`, `comfy_server`, `send`, `serve` as now)
  - `test_encrypts_then_decrypts_the_output_folder` now with `a.png`, reading `found["count"] == 1`.
  - `test_the_type_list_decides_what_is_encrypted` (settings types `"txt"`: `a.txt` sealed, `b.png` not).
  - `test_works_on_another_folder` (a `pics` folder in a second `tempfile.TemporaryDirectory`, since `self.temp` is the user folder and refused; `folder` and `subfolders: false`) and `test_a_refused_folder_is_400_with_its_reason` (folder is the key folder; typed at start, not only in Browse).
  - `test_the_size_limit_skips_and_lists` (`max_mb` 1, a 1.1 MB file: `found.over_limit == 1`, the job's `skipped` names it).
  - `test_cancel` (patch `_change_file` to wait on a `threading.Event`; POST cancel, set the event; the job ends with `cancelled` true).
  - `test_browse_and_count_need_the_key_unlocked` (423 locked, 200 unlocked, browse of a refused folder lists it refused).
  - `test_the_queue_only_blocks_folders_that_overlap_output_or_input` (`queued=1`: `pics` 200, output 409).
  - `test_settings_round_trip` (GET defaults, POST types/max_mb/hide_names, a bad type is 400 naming it).
  - Existing tests (`leaves_the_folder_alone_when_it_should`) stay.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Count in `asyncio.to_thread`. Register the new routes in `add_routes`.
- [ ] **Step 4: Run `test_key_routes.py`, expect OK.**

### Task 6: Popup model (pure page code)

**Files:** Create `web/popup_model.js`; Test `sealed_images/tests/popup.test.mjs`

**Interfaces:** Produces, all pure: `statusLine(state)` (`Unlocked`/`Locked`/`No keys`), `keyLine(state)` (`Private key: stored, locked` and so on), `encryptsLine(state)` (`Save Image encrypts: on`/`off`), `LOCK_CHOICES` (`{15: 'after 15 minutes', tabs: 'when all tabs close', restart: 'when ComfyUI restarts', ...}` for 5, 15, 30, 60, 120, 180), `folderEnabled(state)` (unlocked), `keysOpen(state)` (no private key), `formatSize(bytes)` (`3.2 GB`, 1024 based, one decimal), `confirmation({action, folder, found, hideNames, limitMb})`, `crumbs(path)` (Windows and POSIX), `jobSummary(job)`.

- [ ] **Step 1: Failing tests:** `confirmation` for encrypt gives exactly `Encrypt 214 files (3.2 GB) in D:\Pics: png 180, webp 30, mp4 4. 2 files over 500 MB will be skipped. File names will be hidden. Type your password to go ahead.` (and without the skip and hide sentences when `over_limit` is 0 and `hideNames` false; "1 file" singular); decrypt names the folder and says `12 sealed with another key will be skipped` when `found.other_key` is 12, and gives no type breakdown; `crumbs('D:\\Pics\\x')` is `[{name:'D:', path:'D:\\'}, {name:'Pics', path:'D:\\Pics'}, {name:'x', path:'D:\\Pics\\x'}]` and `crumbs('/a/b')` starts with `{name:'/', path:'/'}`; `jobSummary` covers done, failures (`Not changed: 2 files, for example a; b`), skipped, and `Stopped after 40 of 214.`; the three key lines for no keys, locked, unlocked.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, expect pass.**

### Task 7: The popup: Session and Keys sections

**Files:** Modify `web/popup.js`

**Interfaces:** Consumes `popup_model.js`, `keys.js` (`ask`, `keyState`, `refreshButtons`), the existing key routes. Produces the new layout from the spec's "What the review found" table and its sketch, without the Folder section yet (its old Output folder buttons stay until Task 8).

- [ ] **Step 1: Rewrite the markup and handlers** so that every row of the spec's table holds: a Session section on top (password, Unlock/Lock, "Lock: after 15 minutes" select, which keeps saving at once and says so); one form per section so Enter submits and focus follows the state (password when locked, new password with no keys); a Keys section (open when there are no keys) with a single line "Private key: stored, locked", public key box with Set public key, and separate small forms for Generate new keys, Import private key and Change password, each showing only the fields it needs; messages inside the section they come from with an error and a success look (Unlock reports there too); the new private key as a highlighted callout with Copy and an "I saved it" tick, kept until ticked or the popup closes; Clear public key asks first and says Save Image will then stop with a message until a public key is set. The stored private key is never shown or sent. Keep `refreshButtons()` after every action.
- [ ] **Step 2: Verify live** on the scratch server with keys in each state: no keys (set-up run through, backup callout stays until ticked), locked (focus on password, Enter unlocks, a wrong password shows the error inside Session), unlocked (Lock; the timer select saves), clear public key (asks), replace private key (asks). Check the console for errors and that the dialog fits a narrow window.
- [ ] **Step 3: Run `node --test sealed_images/tests/popup.test.mjs` and the keys page test, expect pass.**

### Task 8: The popup: Folder section and folder browser

**Files:** Create `web/folder_browser.js` (exports `chooseFolder(start: string) -> Promise<string | null>`, no effects on import); Modify `web/popup.js`

**Interfaces:** Consumes the folder routes and `popup_model.js`. Produces the Folder section, shown only while unlocked (otherwise "Unlock to use folders").

- [ ] **Step 1: Build `folder_browser.js`**: a small dialog with the crumbs, Up, sub*folders* from `GET /suaveplan/folder/browse`, refused ones greyed with the reason, "Use this folder".
- [ ] **Step 2: Folder section** per the spec: the folder box (starts as output each time the popup opens, never remembered), Browse, Include subfolders, Hide file names, Types with Reset and the cleaned list shown back (the server message on a refusal), Skip files over N MB; Encrypt folder and Decrypt folder (Upgrade is added in Task 15); the settings are saved through `folder/settings` when changed. Each button counts first (`GET folder?action=...`), shows `confirmation(...)`, asks the password through `ask`, starts the job and follows it, with a Cancel button while it runs; the result uses `jobSummary`. Remove the old Output folder row.
- [ ] **Step 3: Verify live** with a scratch folder of mixed files: count and confirmation text, type list refusals (`*`, `exe`), a refused folder (the key folder) in Browse and when typed, Encrypt then Decrypt round trip, Cancel mid-run on a larger set, locking mid-session disables the section.
- [ ] **Step 4: Run `node --test` on the page tests, expect pass.**

## Part 2: format 2

### Task 9: Sealed file format 2, the key tag and the package name

**Files:** Create `sealed_images/sealed_file.py`, `sealed_images/tests/sealed_samples.py`, `sealed_images/tests/test_sealed_file.py`; Modify `sealed_images/image_formats.py`, `sealed_images/sealed_keys.py`, `sealed_images/tests/test_image_formats.py`

**Interfaces:** Produces in `image_formats.py`: `NOISE_HEADERS = {b"SPSEAL1:": 1, b"SPSEAL2:": 2}`, `pack_noise(body: bytes) -> bytes` (a square noise PNG with the `spSl` marker, pixels `SPSEAL2:` + body + random padding) and `unpack_noise(png: bytes) -> tuple[int, bytes]` (version and the pixels after the text: for format 1 the ciphertext by its length, for format 2 everything after, padding included); `is_sealed` reads both versions. The old `to_noise_image`/`from_noise_image` stay until Task 16. In `sealed_file.py`: `HEADER`, `INFO_SIZE = 2048`, `Info(name: str, mtime_ns: int, atime_ns: int, salt: bytes)`, `Sealed(version, tag: bytes | None, info: bytes, thumbnail: bytes, image: bytes)` (the parts still sealed), `class WrongKey(ValueError)` ("This picture was sealed with another key."), `new_salt() -> bytes` (16 random bytes), `key_tag(public_key: bytes) -> bytes`, `key_state(sealed: Sealed, public_key: bytes) -> str` (`"mine"`, `"other"`, or `"old"` for format 1), `package_name(salt: bytes, name: str) -> str`, `seal_file(public_key: bytes, plain: bytes, info: Info, thumbnail: bytes = b"") -> bytes`, `parse(png: bytes) -> Sealed`, `open_image(sealed, key: PrivateKey) -> bytes`, `open_info(sealed, key) -> Info` (ValueError for format 1), `open_thumbnail(sealed, key) -> bytes` (`b""` when none). A failed open raises `WrongKey` when the tag is present and is not the key's, else the original `CryptoError`. `parse` refuses with "Not a SuavePlan encrypted picture." when lengths claim more than the body holds. In `sealed_keys.py`: `public_key_bytes() -> bytes` (the stored public key, `FileNotFoundError` with the existing message when missing). Test helpers in `sealed_samples.py`: `format1(ciphertext: bytes) -> bytes` (a hand-built format 1 file, no production code), `info(name="a.png")`, `sealed(plain, name="a.png", thumbnail=b"")` (uses the stored public key).

- [ ] **Step 1: Failing tests** (`test_sealed_file.py` uses raw `PrivateKey.generate()` keys; no password hashing)
  - `test_header_test_vector`: `HEADER.pack(b"0123456789abcdef", 2096, 7, 9).hex()` is `3031323334353637383961626364656600000830000000070000000000000009` (kept so another reader can match it).
  - `test_round_trip`: seal, `parse`, open image, thumbnail and info (`Info("Ångström_日本_00001_.webp", 5, 6, salt)`); the PNG has `spSl` at bytes 37 to 41 and its pixels start `SPSEAL2:`.
  - `test_without_a_thumbnail`; `test_the_sealed_info_has_a_fixed_size` (names `"a"` and 700 bytes give the same `len(sealed.info) == 2096`); `test_a_name_too_long_is_refused` (2100 bytes).
  - `test_key_tag`: `"mine"` for the key's file, `"other"` for another key, `"old"` for `format1`; two files of one key have different tags; the tag is `salt + sha256(salt + public_key)[:8]`.
  - `test_package_name`: matches `[0-9a-f]{32}\.png`, equals the formula, differs for different salts, is stable for equal input.
  - `test_reads_format_1`: `parse(format1(SealedBox(pub).encrypt(b"old")))` is version 1, tag None, `open_image` is `b"old"`, `open_info` raises ValueError.
  - `test_the_wrong_key`: format 2 raises `WrongKey`; format 1 raises `CryptoError`; a flipped byte in the sealed image raises `CryptoError`; cut-off and over-claiming files raise ValueError.
  - In `test_image_formats.py`: `unpack_noise(pack_noise(x))` is `(2, x + padding)`; `is_sealed` is true for format 2 files and for a marker-less copy of one; the decompression-bomb test with an `SPSEAL2:` header is refused.
- [ ] **Step 2: Run both modules, expect FAIL.**
- [ ] **Step 3: Implement.** Pack the header and info with `struct`; seal each part with its own `SealedBox(PublicKey(public_key))`.
- [ ] **Step 4: Run both modules and the whole `sealed_images` Python tests, expect OK.**

### Task 10: The prefix reader

**Files:** Modify `sealed_images/sealed_file.py`, `sealed_images/tests/test_sealed_file.py`

**Interfaces:** Produces `read_head(path: str) -> Sealed` (`image == b""`): reads only the start of the file. It checks the PNG signature, takes the header chunk (8-bit RGB, not interlaced) and the `spSl` marker, feeds the image data chunks to a streaming `zlib.decompressobj`, drops the filter byte at the start of every row (rows are `1 + 3 * width` bytes), and stops once it has the header, the sealed info and the sealed thumbnail. Format 1 stops after the version text. Anything else it does not recognise (a copy without the marker, another colour type, a zlib error, a short read) falls back to `parse` of the whole file; a file that is not ours raises ValueError ("Not a SuavePlan encrypted picture.").

- [ ] **Step 1: Failing tests:** `read_head` equals `parse` minus the image for a format 2 file with a 10 KB thumbnail whose info and thumbnail span several rows, one without a thumbnail, and a format 1 file; it reads under 100 KB of a file with a 3 MB image (patch `sealed_file.open` with a counting wrapper); a marker-less compressed RGBA copy (as `copied()` in `test_image_formats.py`) still matches via the fallback; junk and a cut-off file raise ValueError or OSError.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, expect OK.**

### Task 11: Thumbnails

**Files:** Create `sealed_images/thumbnails.py`; Test `sealed_images/tests/test_thumbnails.py`

**Interfaces:** Produces `THUMB_SIDE = 256`, `from_picture(picture: Image.Image) -> bytes` and `of(data: bytes) -> bytes`. Both give WebP bytes as specified above, and `b""` when the picture is already 256 or smaller or cannot be made (not a picture, a decompression-bomb refusal, a broken file); a thumbnail never raises into the encryption.

- [ ] **Step 1: Failing tests:** a 512 x 256 picture gives a WebP of size (256, 128); 100 x 100 gives `b""`; EXIF orientation 6 on a 300 x 100 JPEG gives (85, 256) (orientation applied); a PNG with text metadata gives a thumbnail with no text and no EXIF; RGBA works; a two-frame GIF gives its first frame; random bytes give `b""`; with `Image.MAX_IMAGE_PIXELS = 10` a 100 x 100 file gives `b""` (restore it with `addCleanup`, as `test_image_formats.py` does); `of` takes PNG, JPEG and WebP bytes.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** (`of` opens the bytes and calls `from_picture`).
- [ ] **Step 4: Run, expect OK.**

### Task 12: Every reader takes both formats

**Files:** Modify `sealed_images/sealed_keys.py`, `sealed_images/sealed_nodes.py` (Load Image), `sealed_images/key_routes.py` (`workflow`, `picture`), `sealed_images/folder_sealing.py` (the decrypt read), `web/keys.js`; Tests `test_sealed_nodes.py`, `test_key_routes.py`, `test_folder_sealing.py`, `keys.test.mjs`

**Interfaces:** Produces `sealed_keys.open_file(sealed: Sealed) -> bytes` (RuntimeError with the existing "locked" message when locked, else `sealed_file.open_image(sealed, unlocked)`). The writers are unchanged: they still write format 1 until Tasks 13 and 14.

- [ ] **Step 1: Failing tests:** for a format 2 file (`sealed_samples.sealed`) and a format 1 file: Load Image loads both, `POST /suaveplan/workflow` returns the workflow of both, `/suaveplan/picture` shows both, folder Decrypt gives back the plain bytes of both; a file of another key makes Load Image raise a message containing "another key" and `/workflow` answer 400 with it; `keys.test.mjs`: a marker-less copy whose first pixels are `SPSEAL2:` is restored like one with `SPSEAL1:`.
- [ ] **Step 2: Run the four Python modules and the page test, expect FAIL.**
- [ ] **Step 3: Implement.** `keys.js` `isCopy` tests `/^SPSEAL[12]:/`. Routes and node call `sealed_file.parse` then `sealed_keys.open_file`; `WrongKey` is a ValueError, so the existing catches keep working, and the `workflow` route returns its message when it is the cause.
- [ ] **Step 4: Run the whole `sealed_images` folder, expect OK.**

### Task 13: Save Image writes format 2

**Files:** Modify `sealed_images/sealed_nodes.py`, `sealed_images/filenames.py`, `sealed_images/tests/test_sealed_nodes.py`, `sealed_images/tests/test_filenames.py`

**Interfaces:** Produces `hide_file_names` (`io.Boolean.Input`, default True, optional, after `preview` so saved values keep their places), `filenames.next_number(folder: str, prefix: str, found: int) -> int` (the larger of `found` and the remembered number + 1) and `filenames.remember_number(folder: str, prefix: str, last: int)`. The numbers are kept in `numbers.json` in `sealed_keys.key_directory()`, keyed by SHA-256 of the real folder path and the prefix, so no prefix text is stored. Save Image, per picture: build the original name as now (`<prefix>_<number>_.<webp|png|jpg>` by format), `info = Info(original, now_ns, now_ns, new_salt())`, `thumbnails.from_picture(picture)`, `seal_file(sealed_keys.public_key_bytes(), ...)`. With Hide file names on the file is `package_name(info.salt, original)` (the salt is drawn again if that file exists) and the numbering uses `next_number`/`remember_number`; with it off the file is `<prefix>_<number>_.png` as today (numbering by the folder scan alone). The key is read first, so without a public key nothing is written.

- [ ] **Step 1: Failing tests:** the test helper `save(...)` passes `hide_file_names=False` unless given, so the existing name-based tests keep their meaning. New:
  - `test_defaults`: `list(optional) == ["names", "preview", "hide_file_names"]`, default True.
  - `test_the_file_is_format_2_with_its_info` (unlocked, switch off): `parse` gives version 2; `open_info` name is `shot_00001_.png` for PNG and `shot_00001_.webp` for WebP while the file is `shot_00001_.png`; times within 5 s of now; `open_image` decodes as before.
  - `test_hidden_names`: files are `<32 hex>.png`, `package_name(info.salt, info.name)` equals the file name, the infos hold `shot_00001_.png` and `shot_00002_.png`, and the prefix text is in no file name.
  - `test_numbering_carries_on_across_hidden_files`: two saves give 00001 then 00002; a plain `shot_00005_.png` already in output makes the next one 00006; `numbers.json` holds no `shot`.
  - `test_a_thumbnail_for_a_large_picture_only`: 300 x 200 gives a WebP thumbnail of (256, 171); 8 x 6 gives none.
  - `test_a_hidden_picture_loads` (moved to input, Load Image loads it).
  - `test_filenames`: `next_number` and `remember_number` behave as above, are independent per prefix and folder, and survive a missing file.
- [ ] **Step 2: Run both modules, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run both modules, expect OK.**

### Task 14: The folder job on format 2: names, times, thumbnails, write-new

**Files:** Modify `sealed_images/folder_sealing.py`, `sealed_images/key_routes.py`, `sealed_images/tests/test_folder_sealing.py`, `sealed_images/tests/test_key_routes.py`

**Interfaces:** Produces `change_files(folder, paths, action, key, hide_names, progress)`. Encrypt, per file: read it; `Info(basename, mtime_ns, atime_ns, new_salt())`; `thumbnails.of(plain)`; `seal_file(...)` with the stored public key; check the new file (parse it, the private key opens the image and the info reads back equal, a thumbnail decodes). With `hide_names`: write `package_name(...)` in the same folder with the original's times (the salt is redrawn while the name exists) via `write_whole`, then remove the old file; without it: replace in place as today. Decrypt of a format 2 file: write the plain bytes under the info's name in the same folder (`name_1.ext`, `_2`, ... if another file has it, never overwriting; the package itself counts as free), check, remove the package, set mtime and atime from the info; a format 1 file keeps the old `_decrypted_path` guess and its own times. Log lines name a file by its package name (Decrypt) or `file N of M` (Encrypt), never the original name; `progress["failed"]` keeps relative names for the popup. The route passes `folder_settings.get_settings()["hide_names"]`.

- [ ] **Step 1: Failing tests**
  - `test_encrypt_hides_the_names_and_decrypt_gives_everything_back`: `a.png`, `2026-12-05/b.jpg`, `2026-12-05/clips/c.mp4`, `日本語 のファイル.png` and a 200-character name; after Encrypt each file is a `<32 hex>.png` in its own folder, the info names are the originals, the package mtime is the original's; after Decrypt names, bytes and mtimes are back and no package is left.
  - `test_names_not_hidden_replaces_in_place`: same names, in place, and Decrypt restores them.
  - `test_decrypt_never_overwrites`: `a.png` exists when its package is decrypted: result `a_1.png`, then `a_2.png`; and a package whose info name is its own name is replaced in place.
  - `test_a_crash_between_write_and_remove_leaves_both_files`: `os.remove` (patched with a wrapper that raises only for that file) raising for the old file leaves the plain file untouched and a valid package, and the job lists the failure (same for Decrypt).
  - `test_nothing_is_replaced_by_what_the_key_cannot_open`: the existing wrong public key test; no stray package is written either.
  - `test_thumbnails_only_for_large_pictures`; `test_a_name_taken_by_another_package_draws_a_new_salt` (patch `new_salt` to repeat once); `test_logs_never_name_the_original` (`assertLogs`: a failing Decrypt logs the package name, a failing Encrypt logs `file 1 of 2`, neither the original name).
  - The existing format 1 `.png`-really-webp test stays (built with `sealed_samples.format1`).
  - `test_key_routes.py`: the route job honours the saved `hide_names`.
- [ ] **Step 2: Run both modules, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run both modules and the whole `sealed_images` folder, expect OK.**

### Task 15: Other-key files and Upgrade sealed files

**Files:** Modify `sealed_images/folder_sealing.py`, `sealed_images/key_routes.py`, `web/popup_model.js`, `web/popup.js`, `sealed_images/tests/test_folder_sealing.py`, `sealed_images/tests/test_key_routes.py`, `sealed_images/tests/popup.test.mjs`

**Interfaces:** `ACTIONS` gains `"upgrade"`. `scan(..., public_key: bytes | None = None)` returns also `keys: {"mine": n, "other": n, "old": n}` for the sealed files of decrypt and upgrade, reading each head with `read_head`. Decrypt takes `mine` and `old` and lists `other` in `skipped` with reason "sealed with another key". Upgrade takes `old` (format 1) only. Upgrade per file: decrypt, name = the current base name with a `.png` corrected to `.jpg`/`.webp` by the content (as `_decrypted_path` does), times from the file, `thumbnails.of`, seal as format 2, check, then (hide names) write the hashed name and remove the old file, or (not hidden) replace in place. `found` gains `other_key` and `old_format`; the route takes the public key from `bytes(key.public_key)` at start and `sealed_keys.unlocked_public_key()` (new, raises when locked) for the count.

- [ ] **Step 1: Failing tests:** `scan` over a mine, an other and an old sealed file (decrypt: mine and old in `paths`, other in `skipped`, `keys` counts 1/1/1; upgrade: old only); the Upgrade job turns an old `shot.png` holding WebP into a format 2 file whose info name is `shot.webp`, with a thumbnail for a 300-pixel picture, the old file removed, the package mtime kept (and in place with the switch off); the route accepts `upgrade` and `found.other_key`/`old_format`; `popup.test.mjs`: confirmation for upgrade and the `other_key` sentence for decrypt.
- [ ] **Step 2: Run the three modules, expect FAIL.**
- [ ] **Step 3: Implement.** Add the Upgrade sealed files button to the Folder section (count, confirm, password, Cancel, result like the other two).
- [ ] **Step 4: Run the whole `sealed_images` folder, expect OK; verify live** that Decrypt reports files of another key as skipped after generating new keys, and that Upgrade converts a format 1 file made before this work.

### Task 16: Remove the format 1 writers

**Files:** Modify `sealed_images/image_formats.py`, `sealed_images/sealed_keys.py`, `sealed_images/tests/test_image_formats.py` and any test still using them

- [ ] **Step 1: Find the leftovers:** Grep `to_noise_image`, `from_noise_image`, `NOISE_HEADER\b`, `sealing_box` and `open_sealed` across the pack. Expect only the old definitions and tests.
- [ ] **Step 2: Delete** `to_noise_image`, `from_noise_image`, `NOISE_HEADER` and, if nothing calls them, `sealing_box` and `open_sealed`; the format 1 reader stays in `unpack_noise`/`sealed_file.parse`. Move their test cases to `pack_noise`/`unpack_noise` (the "is a square PNG holding the data", padding, marker, copy, cut-off and bomb tests) and use `sealed_samples.format1` where a format 1 file is needed.
- [ ] **Step 3: Run the whole suite** (`$PY tests/run_tests.py`), expect OK.

## Part 3: the gallery

### Task 17: Gallery server

**Files:** Create `sealed_images/gallery.py`; Modify `sealed_images/sealed_keys.py`, `__init__.py`; Test `sealed_images/tests/test_gallery.py`, `sealed_images/tests/test_sealed_keys.py`

**Interfaces:** Consumes `sealed_file.read_head`/`key_state`/`open_*`, `thumbnails.of`, `sealed_keys.unlocked_public_key()` (Task 15). Produces `sealed_keys.when_locked: list[Callable[[], None]]`, called by `lock()` (which `is_unlocked()` also calls when the time runs out). In `gallery.py`: `listing(path: str, sort: str = "date", query: str = "", offset: int = 0, limit: int = 100) -> dict` with `{"path", "parent", "unlocked", "total", "entries": [{"name", "label", "kind": "folder"|"file", "size", "mtime", "sealed", "key": "mine"|"other"|"old"|None, "picture"}]}` (folders first; `label` is the original name from the info, only while unlocked and known; date sort newest first, name sort by label when unlocked else by name; `query` is a case-insensitive substring of the label or name), `thumbnail(path) -> tuple[bytes, str]`, `picture(path) -> tuple[bytes, str]`, `add_routes(server)` (called from `SuaveplanExtension.on_load`). Routes: `GET /suaveplan/gallery`, `/suaveplan/gallery/thumb`, `/suaveplan/gallery/picture` with `path` relative to output using `/`; 404 outside output, missing or not a picture, 423 for a sealed file while locked, 403 for another key's; every answer `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox`. Paths are resolved and checked to lie inside the real output folder (a link or junction out is refused). Pictures are png, jpg, jpeg, webp, gif, svg; a sealed file counts by the extension of its info name (format 1 by its own name). Thumbnails: plain pictures through `thumbnails.of` (the file when it is small; an svg is served as it is), sealed format 2 from its sealed thumbnail (the decrypted picture when its length is 0), format 1 by decrypting and shrinking. Module-level bounded caches `names` (10000 entries) and `thumbs` (300 entries) are emptied by a function registered in `when_locked`. Infos are read with `read_head` for the entries of the page only, or for the whole folder when sorting by name or searching.

- [ ] **Step 1: Failing tests** (`test_gallery.py`, with `serve`/`comfy_server` imported from `test_key_routes`)
  - listing: folders first, date and name sorts, search, paging (`offset`, `limit`, `total`), `key` values for a mine, an other and a format 1 file, `picture` flags.
  - `test_nothing_names_a_file_while_locked`: with the key locked every `label` is None and the original names are in no part of the JSON text; unlocked they appear.
  - `test_infos_are_read_for_the_page_only_by_date`: count `read_head` calls (patched wrapper): 2 for `limit=2` by date, 5 by name.
  - paths: `..`, an absolute path and a junction out of output are refused; a file that is not a picture is 404.
  - `test_thumbnails`: plain large picture gives WebP of at most 256; a small one gives itself; sealed with a thumbnail gives that thumbnail; sealed small gives the picture; format 1 gives a shrunk picture; other key 403; locked 423; headers set.
  - `test_locking_empties_the_caches` (`names`, `thumbs` empty after `sealed_keys.lock()` and after the timed lock) and `test_the_caches_are_bounded`; in `test_sealed_keys.py`: `when_locked` callbacks run on `lock()` and on a timed lock.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Register `gallery.add_routes` in `__init__.py`.
- [ ] **Step 4: Run the new and the key modules, expect OK.**

### Task 18: Gallery model (pure page code)

**Files:** Create `web/gallery_model.js`; Test `sealed_images/tests/gallery.test.mjs`

**Interfaces:** Produces `createGallery({ getJson, getBlob, makeUrl, revokeUrl, concurrency = 4 })` returning `{ state, open(path), setSort(sort), search(query), more(), thumb(entry), picture(entry), drop() }`. `state` holds `path, parent, entries, total, unlocked, sort, query`. `thumb`/`picture` return an object URL (made with `makeUrl`) or null, fetching at most `concurrency` at a time and reusing what it has; `drop()` revokes every URL it made and empties `state`.

- [ ] **Step 1: Failing tests:** `open` asks `/suaveplan/gallery?path=...&sort=date&q=&offset=0&limit=100`; `more()` appends the next page until `total`; a late answer for a folder left meanwhile is ignored; `thumb` fetches once per entry, never more than `concurrency` in flight; sealed entries get no thumb request while `unlocked` is false; moving to another folder revokes the old folder's thumbs; `drop()` revokes every thumb and picture URL and clears the entries and names.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run, expect pass.**

### Task 19: Gallery dialog and top-bar icon

**Files:** Create `web/gallery.js`; Modify `web/keys.js` (export `unlockKey` and `watchLock(callback)`, called from `refreshButtons` when `unlocked` changes), `sealed_images/tests/keys.test.mjs`

**Interfaces:** Consumes `gallery_model.js`, `keys.js`. Produces the icon (`actionBarButtons`, icon `pi pi-images`, tooltip "SuavePlan gallery") and the dialog from the spec's Part 3: breadcrumb and Up, folder and file tiles, name, lock mark, sort (date, name) and search, tiles loading thumbnails as they scroll into view (`IntersectionObserver`), the large view with previous and next arrows, a lock tile with an Unlock button (using `unlockKey`), "Sealed with another key" tiles, and `drop()` when the key locks (`watchLock`) and when the dialog closes. Thumbnails and pictures are held only as object URLs, revoked as tiles leave view; nothing is stored in IndexedDB or localStorage.

- [ ] **Step 1: Failing page test** in `keys.test.mjs`: `watchLock` callbacks run with the new state when `refreshButtons` sees `unlocked` change, and not when it does not.
- [ ] **Step 2: Implement `keys.js` changes; run the page test, expect pass.**
- [ ] **Step 3: Build `gallery.js`.**
- [ ] **Step 4: Verify live** on the scratch server with a mixed output folder (plain pictures, format 1 and format 2 sealed pictures, a sealed non-picture, a file of another key, subfolders, 300 files): the icon opens the dialog; thumbnails load lazily; locked shows lock tiles without names; unlocking from the dialog loads thumbnails and names; sorting and search by original name; the large view and arrows; locking from the popup empties the dialog at once and the Network tab shows `no-store`; leaving the output folder is impossible.

### Task 20: Docs and the final run

**Files:** Modify `sealed_images/docs/2026-12-05-key-popup-design.md` and `sealed_images/docs/2026-12-05-sealed-images-design.md` (a one-line "Superseded in part by `2026-12-06-folders-thumbnails-gallery-design.md`" at the top, plus a corrected "Output folder" section or format paragraph where it now says something untrue); `sealed_images/docs/2026-12-06-folders-thumbnails-gallery-design.md` (mark approved, and record any ruling made during the build)

- [ ] **Step 1: Update the docs.**
- [ ] **Step 2: Run everything:** `$PY tests/run_tests.py`; expect all Python and page tests OK, with the counts reported against the baseline.
- [ ] **Step 3: Live pass** on the scratch server through the whole flow: set up keys, Save Image with hidden names (and with the switch off), Load Image from the gallery file names, Encrypt and Decrypt a folder other than output, Upgrade an old file, the gallery. Report what was and was not checked.
