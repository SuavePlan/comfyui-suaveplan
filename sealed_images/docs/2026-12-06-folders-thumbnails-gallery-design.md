# Folder section, hidden names, encrypted thumbnails and gallery: design

Written 2026-12-06, after a review of the key popup and a talk about folders, thumbnails, a gallery and hiding file names. **Approved and built on 2026-12-06.** Opening a picture's workflow and deleting it from the gallery were added at the user's request after the build had begun (Part 3); the changes the build made to this text are listed under Decisions. It builds on [the key popup design](2026-12-05-key-popup-design.md) and [the sealed images design](2026-12-05-sealed-images-design.md).

## Intent

Three things, in the order they get built:

1. Encrypt and decrypt folders other than output, from the key popup, with a safe list of file types the user can edit. The popup is reorganised at the same time, because the review found it confusing.
2. Let an encrypted file carry its own original name and a small encrypted thumbnail. The file on disk gets a meaningless name, and a picture can be shown without decrypting the whole file. A short tag in the header says which key sealed it.
3. A gallery, opened from an icon in the top bar, showing thumbnails of everything in the output folder and its subfolders. A picture is decrypted in full only when it is chosen.

Why: an encrypted picture is noise to every viewer, so browsing them needs the key, and reading and decrypting every file to draw a grid does not scale. The folder job is also fixed to the output folder, which holds more than media (model merges, LoRA extracts and training write `.safetensors` there, and `SaveLatent` writes `.latent`), so the button that encrypts "every file" there is a hazard as it stands.

The names are the other half. A sealed picture is noise inside, but its name still says when it was made, what kind of file it is, and often what it shows: a save prefix can carry prompt words, so a name can hold the prompt itself. With encryption on, the name goes inside the sealed file and the file on disk is given a hash for a name.

## Goals

- Folder jobs on any folder that is safe to encrypt, with the same confirm-and-verify care as now.
- One editable, comma-separated list of file types that Encrypt works on, with a safe default.
- A popup a person can follow without guessing which password goes where.
- A gallery that is quick on a folder of a thousand pictures and never leaves a readable copy behind.
- With a public key set, what a sealed file is called, and so what kind of file it is, are inside the sealed file; on disk it is a salted-hash name with a `.png` extension. Decrypting gives every file its name and times back.
- A sealed file tells, before anything is decrypted, whether it was sealed with the key in use, so a folder or a gallery holding files of another key says so plainly.
- Every file sealed so far keeps working, for good.

## Non-goals

- Streaming or chunked encryption for very large media. Large files are skipped by a size limit instead (see Part 1).
- Audio waveforms: audio is an icon. (Playing video and audio in the gallery, and a video's first frame as its thumbnail, were added on 2026-12-08. A file that plays is decrypted whole into memory when chosen, and only the one being played is kept.)
- Renaming, moving or tagging from the gallery. (Deleting a picture and opening its workflow were added later: Part 3.)
- Hiding folder names, file sizes, dates or counts, or wiping old plaintext from the drive (as before, see "Not protected"). Only file names are hidden.
- Choosing a sealed file by its original name in the Load Image nodes: their lists show the package names until a gallery pick exists (a later design).
- More than one recipient key, sharing, or any change to how keys, passwords or the lock work. The key tag only makes room for several keys; it does not add them.

## Anti-goals

Any of these would make it a failure even if it works:

- A way to encrypt models, code, configuration, key files or ComfyUI's own folders by accident.
- A thumbnail or gallery path that leaves a decrypted picture on disk or in the browser's cache, or keeps showing one after the key locks.
- A thumbnail that fails and takes the encryption of its file with it.
- A change to the format that makes an existing sealed file unreadable.
- A name that cannot be got back: a sealed file whose original name is lost, or a decrypt that gives a file the wrong name or overwrites another file.
- An original name in the clear after hiding it: in a log line, an error message, or a gallery answer while the key is locked.

## Constraints

- ComfyUI's server is Python; the page code is flat in `web/`; nothing is served from outside `web/`. No new dependencies: Pillow, PyNaCl and `av` are already there. No outbound network use.
- Sealed files are PNGs of noise, written uncompressed (`compress_level=0`), not interlaced, with the `spSl` marker chunk after the PNG header. Callers of `pack_noise` are Save Image (`sealed_nodes.py`) and the folder job (`folder_sealing.py`); readers are `unpack_noise`, `is_sealed`, and `isCopy` in `web/keys.js`, which looks for the `SPSEAL1:` or `SPSEAL2:` text in the first pixels of a copy that lost its marker.
- Save Image finds its next number by scanning the folder for names that start with its prefix (`folder_paths.get_save_image_path`), which hashed names defeat. Its own counter is part of this design.
- Paths and extensions typed or sent from the page are untrusted: the server checks them again, at the point of use.

## Part 1: the popup and the Folder section

### What the review found, and what changes

| Found | Change |
|---|---|
| Three password boxes always shown, told apart by placeholders only; which one applies depends on the state | Only the fields an action needs, each labelled |
| Unlocking, what is done every session, sits in the middle | A Session section at the top: password, Unlock/Lock, lock timer |
| Save does several jobs and is always on; the lock timer saves at once | Separate small actions: Generate new keys, Import private key, Change password, Set public key. The timer keeps saving at once and says so |
| A never-filled private key box, and a second one for the backup | One line, "Private key: stored, locked". The backup is a highlighted callout with Copy and an "I saved it" tick, and it stays until ticked or the popup closes |
| Clearing the public key has no confirmation and turns encryption off | Asks first, and says Save Image will then stop with a message until a public key is set (it never writes an unencrypted picture) |
| Messages at the bottom, all alike | Messages inside the section they come from, with error and success looks. Unlock reports too |
| "Lock again after: on restart", "Encryption: Enabled" | "Lock: after 15 minutes / when all tabs close / when ComfyUI restarts", "Save Image encrypts: on / off" |
| Enter does nothing, Password is focused even with no key | Each section is a form; Enter submits it; focus follows the state |
| No cancel for a folder job; no path, size or folder named in the confirmation | See the Folder section |

Layout:

```
SuavePlan keys                                   ● Unlocked
┌ Session ───────────────────────────────────────────┐
│ Password [__________] [Unlock]   (Lock once open)   │
│ Lock: [after 15 minutes ▾]                          │
├ Folder (while unlocked) ────────────────────────────┤
│ [ D:\ComfyUI\output            ] [Browse…]          │
│ [x] Include subfolders   [x] Hide file names        │
│ Types [png,jpg,jpeg,webp,gif,…        ] [Reset]     │
│ Skip files over [500] MB                            │
│ [Encrypt folder] [Decrypt folder] [Upgrade sealed files]  (Cancel when running)
├ Keys ▸ (open when there are none) ──────────────────┤
│ Public key […]        Private key: stored, locked   │
│ [Generate new keys] [Import private key…] [Change password…]
└─────────────────────────────────────────────────────┘
```

Setting up with no keys is a short run through: a new password and its repeat, Generate, then the backup callout.

### The Folder section

Replaces "Output folder" and its two buttons.

- **Folder.** Starts as ComfyUI's output folder each time the popup opens (never remembering the last pick, so a past choice is not re-run by accident). It can be typed or chosen with Browse. The server resolves it and applies the same checks to both.
- **Browse** is a small dialog backed by the server: a breadcrumb, an Up button, and the sub*folders* of the current one (never file names). Folders that are refused are shown greyed with the reason. "Use this folder" fills the box. A browser cannot give the server a path, and a native dialog from Python breaks on remote or headless setups, so a server-side browser is the way.
- **Refused folders.** The folder is refused if it is, contains, or lies inside: the key folder (`user/__suaveplan`), ComfyUI's install folder, the user folder, any model folder, `custom_nodes`, an operating-system folder, a drive root, or the user's home folder itself. The exception is ComfyUI's own output, input and temp folders and what is inside them, which by default sit inside the install folder. Links and junctions are not followed, as now. The builder lists the exact folders per platform; every refusal tells the reason.
- **Include subfolders**, on by default (as the output job is today).
- **Hide file names**, on by default and saved on the server like the other settings. On, Encrypt and Upgrade give each file the hashed name described in Part 2. Off, a file keeps the name it has and is replaced in place, as today. Either way the original name goes inside the sealed file, so Decrypt always has it.
- **Types.** One comma-separated list of extensions, saved on the server (like the lock timer) so it sticks, with Reset. Default, the media ComfyUI and its common custom nodes write: `png,jpg,jpeg,webp,gif,svg,mp4,mov,webm,mkv,mp3,wav,flac,opus,ogg,glb`. Left out on purpose: `.latent` and `.safetensors`.
  - Entries are lowercased, stripped of dots and spaces, letters and digits only, no duplicates. `*`, path characters and an empty list are refused with a message, and the cleaned list is shown back.
  - A short **never-list** wins over anything typed, and a typed entry from it is refused with its name: model files (`safetensors ckpt pt pth bin gguf onnx`), code and configuration (`py pyc js json yaml yml toml ini cfg bat cmd ps1 sh exe dll`), keys and databases (`key db sqlite`). It is checked again when a job starts, in case the saved list was edited by hand.
  - The list applies to **Encrypt only**. A file with no extension never matches.
- **Decrypt ignores the list and the size limit.** It takes only files carrying the encrypted marker, so it is safe anywhere, and a list edited after encrypting must never strand files. It gives each file its original name and times back (Part 2). Files sealed with another key, by their key tag, are skipped and listed as such.
- **Upgrade sealed files** (the third button, built in Part 2) works on sealed files in the old format, which have no thumbnail and no stored name, in the chosen folder. It adds both and, with Hide file names on, gives the file its hashed name. It ignores the list too: it only touches sealed files. Same folder rules, confirmation, Cancel and result as the other two. It needs the unlocked key, to open the old files.
- **Size limit.** Files over it (default 500 MB, saved on the server) are skipped on Encrypt and listed as "over the size limit" in the result. The reason is memory: a sealed file is built whole, and by a rough count from the code several copies of it (the file, its encrypted copy, the pixel buffer, the image, the PNG, then the check that decrypts it again) are alive at the peak.
- **Counting** moves off the server's event loop (it walks the folder) and returns the count, total size, the count per extension, how many are over the limit, and three sample names. For Decrypt and Upgrade it also counts the sealed files of this key, of another key (from the key tag) and in the old format, which has no tag.
- **Confirmation** names the folder, for example: "Encrypt 214 files (3.2 GB) in D:\Pics: png 180, webp 30, mp4 4. 2 files over 500 MB will be skipped. File names will be hidden." Only a Decrypt ends "Type your password to go ahead.", and is refused without it even with the key unlocked, since it leaves readable copies. Encrypt and Upgrade take no password. With the key unlocked, it opens each new file to check it before the original goes. Encrypt runs while locked too, since the public key does the encrypting: no file can be opened to check it then, but the public key is still compared with the private key's, from a copy of that kept beside it (`private.key.pub`, written when the private key is stored or unlocked). A key stored before that copy existed has to be unlocked once.
- **Cancel** stops after the file in hand and reports "Stopped after 40 of 214". Files already changed stay changed; running Encrypt again finishes the rest.
- **Names in output.** The result list in the popup shows original names (the page has just been unlocked). The server's log lines name a file by its package name, or by its place in the job ("file 40 of 214") before it has one, never by its original name.
- **Queue busy.** A job is refused while the queue runs only if the folder is, contains, or lies inside the output or input folder (it is where a run writes).
- **While locked** the Folder form stays in view with Encrypt usable and Browse, Decrypt and Upgrade greyed out, and the gallery button is left out of the top bar. Browsing, and counting sealed files, need the unlocked key, so the server does not list a person's folders to anyone who can reach it; the count for an Encrypt gives numbers and no file names.
- The output folder now follows the same type list. This is a change: today it encrypts every file.

Routes (names are the builder's): browse folders, count (extends `GET /suaveplan/folder`), start (`POST /suaveplan/folder` gains a folder and the subfolders choice; the type list, the limit and the hide-names switch are read on the server, never sent by the page), cancel, and read/write the three settings.

## Part 2: sealed format 2, with hidden names and an embedded thumbnail

### Layout

The pixel stream of a sealed file changes from

`SPSEAL1:` | image length (8 bytes) | sealed image | random padding

to

`SPSEAL2:` | key tag (16 bytes) | info length (4 bytes) | thumbnail length (4 bytes) | image length (8 bytes) | sealed info | sealed thumbnail | sealed image | random padding

- The **key tag** says which key sealed the file, so that a wrong key is known before anything is decrypted (below).
- The **info** is the file's original name and times (below). Every format 2 file has one. It is sealed on its own and sits in front of the thumbnail, so the gallery can read a name without touching the picture.
- A thumbnail length of 0 means there is none. No flag bit: it would say what the length already says, and the header is whole bytes anyway because the sealed bytes must start on a byte.
- The thumbnail and the image are each sealed on their own, with the same public key, so showing the thumbnail never touches the image.
- Lengths are big-endian. They are the one thing left in the clear. The info is padded to a fixed size, so its length says nothing; the thumbnail length shows roughly how complicated the picture is and nothing else.
- `unpack_noise` and `is_sealed` accept both versions; `isCopy` in `web/keys.js` looks for both texts. A file in format 2 meeting the version of the pack from before refuses cleanly ("Not a SuavePlan encrypted picture"). New files are always written as format 2, with a thumbnail length of 0 when they have no thumbnail. The existing tests that pin the format 1 layout (`test_image_formats.py`, the pixel offsets and the `SPSEAL1:` bomb file) keep a hand-built format 1 file, so reading it stays covered.
- The bitpacker at `S:\web\genesis` is TypeScript and cannot be loaded by ComfyUI's Python server, and its bit-level packing saves nothing for a header of whole bytes. The header is written with `struct`, in the same declared-fields style, with a known test vector kept in the tests so a TypeScript reader could match it later.

### The key tag

- 16 bytes in the clear, right after the version text: a random 8-byte salt, then the first 8 bytes of SHA-256 over the salt followed by the **public** key. Checking a file against a key is one hash. The private key never goes into a file, in any form.
- The salt is new for every file. Two files of one key show unrelated tags, so tags cannot be used to group files; only someone holding a candidate public key can test it, and the public key already sits in the clear in `user/__suaveplan`.
- Eight bytes of hash means a wrong key matches by chance once in 2^64. The tag is a hint, not the security: the sealed boxes still authenticate everything, and a damaged or lying tag can only make a file look foreign.
- Used for three things. The folder job: a file with another key's tag is skipped and counted as "sealed with another key", not tried and failed one by one. The gallery: a tile that says so (Part 3). One picture that will not open: the message says "sealed with another key" where today it says it could not be decrypted. Opening a single file still tries the key whatever the tag says, so a damaged tag costs only the hint.
- Format 1 files have no tag: they are tried, and failures are reported as today.
- Keys can change today (Generate new keys, Import private key), and files of the old key then become unreadable; the tag makes that visible. It does not add several keys, which stays a non-goal; it is what a later design would match against a list of keys.

### The info block

- Holds the original file name with its true extension (the name only, not the folder; Save Image records the name it built, such as `ComfyUI_00123_.webp`), the file's modified and accessed times, and the random salt that made the package name. It is padded with zeros to a fixed 2 KB before it is sealed, room for the longest name any file system ComfyUI runs on allows, so the sealed size says nothing about the name.
- Times are nanoseconds since the epoch. Python cannot set a file's creation time on Windows, so that one is not restored: it will show the time of the decrypt.
- Written wherever a file is sealed: Save Image (the name it built, the time of the save), the folder job (the file's own name and times), and Upgrade (the current name and times, the extension corrected by what the file really is, as Decrypt does today for old files).

### Package names

- **The rule:** a file is renamed only when it is sealed and Hide file names is on. When no encryption is involved, or the switch is off, a file has the name the Save Image node's prefix box gives it (`filename_prefix` resolved as now, then ComfyUI's number, such as `ComfyUI_00123_.png`), and nothing about its name changes.
- With Hide file names on, a sealed file is written as `<hash>.png` in the same folder. The hash is SHA-256 over a fresh random 16-byte salt followed by the original name, as hex cut to the first 32 characters (128 bits: no collisions to worry about, and a short name for Windows paths). The salt is kept in the info, so a name can be recomputed from the info and checked; nothing else can recompute it.
- Always `.png`, whatever the file was: sealed pictures, video and sound look alike, and any other extension would give away which is which. Inside it is a PNG anyway.
- Two files with the same name get different packages because their salts differ. If a package of that name exists (never expected), the salt is drawn again.
- Only the file name is hidden. The folder part of Save Image's prefix stays as it is (the default `{{YYYY-MM-dd}}/` makes dated folders).
- The package keeps the original file's modified time, so sorting by date in the gallery needs no decrypting.
- The Load Image nodes list the package names until the gallery can feed them (a later design).

### Save Image

- The sealed Save Image writes nothing without a public key (unchanged), so a hashed name always goes with a key, and the no-encryption half of the rule above is reached today only through the switch. It gains a last input, `hide_file_names` (default on), last so that the saved values of existing workflows keep their places. A workflow saved before has no value for it and takes the default: its next pictures are saved under hashed names. With the switch off the file is named by the prefix box, as in the rule above.
- It builds the original name as it does now (prefix, number, true extension), seals it into the info with the picture, and writes the package under the hashed name.
- Numbering: the folder scan that finds the next number cannot see through hashed names, so Save Image keeps its own counter: a file in `user/__suaveplan` that maps a hash of the folder and prefix to the last number used. The next number is the larger of that and what the scan finds, so plain files from before, and files put back by Decrypt, are still counted. With the switch off nothing changes.

### The folder job and Decrypt

- With Hide file names on, Encrypt and Upgrade become "write the new file, check it, remove the old one", where today the file is replaced in place. The new file is checked as now (the private key is seen to open it, the info reads back, the thumbnail decodes) before the old one goes. A crash between the steps leaves both files and never neither. Running the job again then makes a second sealed copy of that one file: both show the same name in the gallery and either can be deleted. With the switch off the file is replaced in place as today.
- Decrypt writes the original under its original name (from the info) in the same folder, checks it, removes the package, and sets the times back. If the name is taken by another file, it becomes `name_1.ext`, then `_2`, and so on: nothing is overwritten. The guess of `.jpg` or `.webp` for a `.png` name, made from the file's first bytes, is no longer needed for format 2 files; format 1 files keep it.

### The thumbnail

- WebP, longest side **256 px** (one constant, so it can be changed later), never enlarged, aspect kept, orientation applied, quality about 80, no metadata. In particular the workflow and prompt are never copied into it; they stay in the sealed image. Animated pictures give their first frame. Expect 6 to 20 KB.
- When the picture is already 256 px or smaller, there is no thumbnail (length 0) and the gallery uses the picture.
- A thumbnail that cannot be made (a decompression-bomb refusal, a broken file) is a length of 0, never an error of the encryption.
- A video's thumbnail is its first frame, turned as a player turns it and made even when the frame is small, as a video cannot stand for itself (added 2026-12-08).
- Made where the plaintext is at hand: Save Image (it holds the picture), and the folder job (it opens pictures with Pillow and videos with PyAV, which ComfyUI brings; other files get none).
- The folder job's check, "the original is replaced only by something the private key is seen to open", also opens the info and the thumbnail, and checks that the info reads back and the thumbnail decodes.

### Reading only the info and the thumbnail

The sealed file is an uncompressed, non-interlaced PNG, so its pixel bytes come first and in order. A prefix reader reads the first part of the file (the PNG header, the `spSl` chunk, then the image data chunks), feeds them through a streaming zlib decompressor, drops the one filter byte at the start of every row, and stops once it has the header, the info and the thumbnail (or only the info, when a name is all that is wanted). That is a few KB to a few tens of KB from disk, not the file's size. A file whose structure it does not recognise (a copy that was re-saved or went through the clipboard) takes the full reader. The prefix reader is tested against the full reader on real sealed files.

### Files that already exist

Format 1 files have no thumbnail and no stored name. In the gallery they appear under the name they have on disk (it was never hidden), and are shown by decrypting the picture and shrinking it, kept in a bounded in-memory cache that is emptied when the key locks. A new folder action, **Upgrade sealed files**, opens each such file (key needed), builds the thumbnail and the info, and reseals it as format 2, under a hashed name when Hide file names is on, with the same check and the same care as Encrypt. A later change of the thumbnail size would use the same action.

## Part 3: the gallery

- An icon in the top bar beside the key button (the same `actionBarButtons` hook) opens a large dialog.
- Shows the output folder: folders first as tiles, then files, with a breadcrumb and an Up button. It cannot leave the output folder (the path is resolved, checked against the output folder, and links and junctions that escape are refused).
- Sorted by date, newest first by default (a sealed file keeps the original's date), with a choice of name, and a search box on names. A tile shows the thumbnail, the original file name read from the info, and a lock mark when sealed. Names and search need the infos of a folder: the server reads them lazily, a few KB each, into a bounded cache that is emptied when the key locks.
- A **picture** tile (png, jpg, jpeg, webp, gif, svg) shows a thumbnail: a sealed file's decrypted one, a plain file's made on the fly. Other types are tiles with an icon, name and size. Choosing a picture opens it large with arrows to the next and previous: sealed ones are decrypted in full only now, plain ones are served as they are. Video and audio (added 2026-12-08) play in the same view. A video tile shows its thumbnail under a play mark and has the picture's card actions, its workflow read from the video's metadata. A video sealed with no thumbnail inside has one made when its tile is first shown, by decrypting it. An audio tile has a speaker icon and the same two actions.
- Listing is paged and the thumbnails load as tiles scroll into view, a few at a time.
- **Another key:** a sealed file whose key tag is not the key in use gets a lock tile that says "Sealed with another key", with no name or thumbnail, and unlocking does not open it. Format 1 files have no tag; one that will not open is marked as unreadable.
- **Locked:** sealed files show a lock tile with their date and size and no name (the package name is only a hash), with an Unlock button that asks for the password as the nodes' Unlock does. On unlock the thumbnails load. **When the key locks, the gallery drops every thumbnail, picture and name it holds** (it follows the same state change `web/keys.js` already follows for the loaders' pictures), and the server drops its thumbnail and name caches.
- Every thumbnail and picture is served `no-store`, as the Load Image picture route is. The page keeps them only as object URLs, revoked when the folder is left, the key locks or the dialog closes (full size pictures are held five at a time), and never in IndexedDB or localStorage.

- **Card actions** (added at the user's request). A picture tile shows two small icons at the top right of its thumbnail when it is hovered or focused (always, on a touch screen), and the large view has the same two as buttons. One opens the picture's workflow in a new ComfyUI tab, named after the picture: the server reads it from the picture (the decrypted one when sealed, so it needs the unlocked key), the page hands it to ComfyUI as a workflow file, as if it had been dropped, and the gallery closes because it is modal. A picture with no workflow says so and nothing opens. The other deletes the picture after a confirmation that it cannot be brought back (ComfyUI has no trash, and a library for one would be a new dependency). Only what the gallery treats as a picture can be deleted through it, and only inside the output folder; a locked sealed tile has no icons, because it shows nothing to say what would be deleted.

## Approaches

| Question | Chosen | Passed over, and why |
|---|---|---|
| Where the thumbnail lives | Inside the sealed file (the user's idea): self-contained, moves with the file, one thing to keep in step. Costs 1 to 2% in size and a format version | A file beside each picture or one encrypted pack per folder: faster for huge folders, but it falls out of step when files are renamed or deleted and leaks the file count. Thumbnails made only when asked: nothing changes in the format, but a first view reads gigabytes |
| How a folder is chosen | A server-side folder browser, with a typed path | The browser's own directory picker: gives no path, and the work is on the server. A native dialog from Python: breaks on remote and headless setups and blocks the server |
| What keeps a chosen folder safe | Refused folders, a type list with a never-list, and a counted confirmation | An allow-list of folders approved once: safer, more set-up, left for later if this proves too loose. Output only, as now: no new reach |
| The header | `struct`, whole bytes, a version string | A flag bit (no saving). The TypeScript bitpacker (cannot load in Python) |
| Huge files | A size limit, files skipped and listed | A chunked format: a different design, not now |
| Where the original name lives | In a sealed info block inside the file: it moves, copies and renames with the file, and nothing needs keeping in step | An encrypted index per folder: one file to lose or corrupt, and a copied file loses its name. A sidecar file per picture: leaks the count and falls out of step |
| The package name | A hash of a fresh random salt and the original name, the salt kept in the sealed info, cut to 32 hex characters, always `.png` (the user's idea) | A plain random name: as strong, but the salted hash costs nothing more and was asked for. An unsalted hash: names like `ComfyUI_00001_.png` are easy to guess, and the hash would confirm the guess. A keyed hash: finds a file by name without opening it, but a key change renames everything and equal names give equal packages |
| Save Image numbering | Its own counter file, taking the larger of that and the folder scan | Reading the numbers back from the sealed infos: Save Image would have to decrypt a folder's infos to save one picture |
| Telling which key sealed a file | A tag in the header: a per-file salt and part of a hash of the public key (the user's idea) | Relying on the sealed box failing: works, but only after reading the whole file, and a wrong key cannot be told from damage. An unsalted fingerprint: groups every file of one key, on this drive and on any other. A numbered key id: needs a registry and means nothing once a key is imported |

## Decisions

The user's: the Folder section replaces the output-only part of the popup and starts at output, with Encrypt and Decrypt buttons; one editable comma-separated list of safe extensions; the thumbnail sealed inside the file, in front of the picture; 256 px WebP; the gallery icon, thumbnails of the output folder with subfolder navigation, the picture decrypted only when chosen; the original file name and its metadata sealed inside the file whenever a public key is supplied, the file on disk named by a salted hash of the name with a `.png` extension, the gallery showing the original name, and Decrypt giving files their original names and times back; the name left as the prefix box gives it whenever no encryption is involved; a salted hash of the key, or part of it, in each file, to tell whether the key in use is the right one when there may be several.

My calls, to check while reading: the default list; the never-list; a 500 MB default limit; the refused-folders set and its exception for output, input and temp; the folder section and browsing being on only while unlocked; Decrypt ignoring the list and the limit; subfolders on by default; the folder resetting to output each time; the password still asked while unlocked; format 2 with a length instead of a flag bit; no thumbnail under 256 px; `struct` rather than the TypeScript bitpacker; the first release of the gallery being pictures only; the output folder following the type list; the popup layout above. For the names: a fresh random salt per file, kept in the sealed info (so "salted hash" holds, and in strength it equals a random name); SHA-256 cut to 32 hex characters; the info padded to a fixed 2 KB and always written, so every format 2 file carries it; the true extension recorded; modified and accessed times restored, creation time not; the package keeping the original's modified time; a "Hide file names" switch, on by default, on the Folder section and on Save Image, deciding only whether the file is renamed; Save Image's own counter file; folder names left readable; write-new, check, remove-old in place of replacing in place; the `_1` suffix when a restored name is taken; logs naming packages, never originals; the gallery's names and name search only while unlocked; "Add thumbnails" becoming "Upgrade sealed files". For the key tag: 16 bytes (an 8-byte random salt and 8 bytes of SHA-256 over the salt and the public key); only the public key is hashed; the tag as a hint that bulk jobs and the gallery obey and a single open does not; no tag in format 1 files; Save Image with no key still writing nothing, as today.

Changes made while building, from the ledger of the build:

- Part 1: the output, input and temp folders, and what is inside them, are exempt from the user-folder rule too (a user who passes `--user-directory` as a parent of output would otherwise lose output); registered model folders that lie inside them no longer make them refused, though those folders stay refused when chosen. Encrypt and Upgrade are refused when the stored public key is not the one that belongs to the private key. Decrypt takes the name inside a package only when it is a plain file name, because anyone can write a package named `../..\x`. Log lines name the class of an error, never its text, which carries paths.
- Part 2: the noise PNG is written by hand in `image_formats.py` (rows with no filter, image data in chunks of 64 KB), because Pillow filters the rows and the start of the file could then not be read alone. A sealed file whose head is cut short is counted under no key, taken by Decrypt and left by Upgrade, so one damaged file does not stop the count of a folder.
- Part 3 server: a request for a locked key is answered 423, a wrong key 403, a file that is missing, outside output or no picture 404, and any other damage 422, all with `no-store`, `nosniff` and `Content-Security-Policy: sandbox`. The server's name cache holds 10 000 entries and its thumbnail cache 300 (only for sealed files with none inside, whose thumbnails are made by opening them: format 1 pictures, and videos sealed before they had them), both stamped with the unlocked key and emptied when the key locks.
- Part 3 page: the listing's search text is sent as `q`. A thumbnail the server refused is held as empty until the folder is opened again. A picture whose thumbnail the browser cannot decode shows the unreadable icon.

## Build order

Each step is finished, tested and usable alone.

1. **Part 1, server side:** settings (types, limit, never-list and its checks), the refused-folders checks, counting off the event loop with the breakdown, the folder job with a folder, subfolders, the type list, the limit and Cancel. Tests first, notably the refusals (contains, inside, junction, drive root, the output exception) and that Decrypt ignores the list.
2. **Part 1, page side:** the popup rework and the folder browser.
3. **Part 2:** format 2 with the key tag, the info block, the package name and the prefix reader first, with tests that format 1 files still open; then Save Image (hidden names, its counter, thumbnails); then the folder job's write-new, check, remove-old Encrypt and Decrypt with names, times, thumbnails and the key tag skip; then Upgrade sealed files.
4. **Part 3:** the gallery's listing and thumbnail routes, then its dialog.

## Left to the builder

Exact refused folders per platform and the exact never-list; the route names and the shape of their answers; file names for the settings; markup and styles; the size of the thumbnail cache and the number of thumbnails fetched at once; the prefix reader's read size; how the page tests stand in for the server; the exact layout of the info block; the name and shape of the counter file.

## Tests, in outline

- Python: extension cleaning and refusals; the never-list at save and at job start; refused folders; the count with its breakdown; the size limit; Encrypt using the list and Decrypt ignoring it; Cancel; format 2 round trip; format 1 still opening; the prefix reader against the full reader; no thumbnail for small pictures; a failed thumbnail leaving a sealed file with length 0; tampered and wrong-key files; the gallery routes refusing paths outside output and locked requests; the info round trip (names with any characters, long names, times) and its fixed sealed size; package names (32 hex characters, `.png`, the same name with different salts giving different packages, recomputed from the info); the name left alone when no encryption is involved or the switch is off; Save Image's counter with hashed names, with plain files already there and after a Decrypt; the write, check, remove order (a failure in the middle leaves both files, never neither); Decrypt restoring names and times and adding a suffix rather than overwriting; the key tag (matches its own key, not another, different tags for two files of one key, never made from the private key); files of another key skipped and counted by the folder job and shown as such by the gallery, while a single open still tries; no original name in any log line, nor in a gallery answer while locked.
- Page: the popup's sections for each key state; Enter submitting; the type box's messages; the folder browser; the gallery locking and dropping its pictures and names, and its another-key tile.

## Not protected

As before: previews in the temp folder and pictures in the input folder stay readable, and replacing a file does not wipe the old one from the drive. In addition: while the key is unlocked, thumbnails, pictures and original names are shown in the clear in the page and held in the server's memory, and a thumbnail is a small picture of the content, readable by anyone with the key. Still visible to anyone with the drive: folder names (including the folder part of a save prefix, which can carry prompt words), the modified time and size of each file, how many files there are, the thumbnail length, the creation time of each package, the counter file's hashes with the last number of each, and, to anyone who holds the public key (which sits in the clear beside the keys), which files carry its key tag. The old names of files that were plain before they were sealed may stay in the drive's free space, in the operating system's caches and in backups, as their contents may.
