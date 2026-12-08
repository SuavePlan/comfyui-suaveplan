# Key popup and folder encryption: design

Approved in conversation on 2026-12-05. It replaces `make_keys.py`. Superseded in part by [the folders, thumbnails and gallery design](2026-12-06-folders-thumbnails-gallery-design.md): the popup was reorganised, and its Folder section replaces the output-only section below.

## Intent

Manage the keys from inside ComfyUI instead of running a script, and encrypt or decrypt what is already in the output folder.

## The popup

A key button in the top bar opens it.

- Public key box with Clear. Private key box with Clear.
- The stored private key is never shown or sent to the page. The box is for pasting a new one. After Generate keys the new key is shown once, to back up.
- Password, new password, repeat.
- "Lock again after": 5, 15, 30, 60, 120, 180 minutes, all tabs closed, on restart (default).
- Generate keys, Unlock/Lock, Save, Close, and the Folder section's Encrypt, Decrypt and Upgrade sealed files.

## Keys

- While a private key is stored, changing or clearing either key needs its password. With only a public key stored there is none to ask for.
- Replacing or clearing the private key asks to confirm. A forgotten password means deleting `user/__suaveplan` by hand.
- Pasting a private key fills in its public key. A different public key is kept, with a warning.
- Save with an empty public key box fills it in from the stored private key. A new password alone changes the password.
- Minutes count from the unlocking. "All tabs closed" locks 15 seconds after the last tab, so a reload does not count. "On restart" is until ComfyUI stops: the opened key is only in memory.

## Folder

Starts at the output folder each time the popup opens; any other folder can be typed or browsed to, unless the server refuses it (see the later design).

- Encrypt takes the files whose extension is in the saved list of safe types, in the folder and its subfolders. It skips files that carry the encrypted marker. Decrypt takes only files that carry it, whatever their type, and ignores the list. Running one again finishes what is left.
- Both show how many files will change and ask for the password.
- A file is replaced only once its new version is complete, and Encrypt first checks that the private key opens it. A file that fails is left as it was and listed.
- Dates stay. Names stay too, unless Hide file names is on: then an encrypted file gets a hashed name and Decrypt gives the original name back. A decrypted `.png` that turns out to be WebP or JPEG (as SuavePlan Save Image writes them) gets that extension, never over another file.
- Left alone: empty files, and links or junctions. Refused while the queue is busy, when the folder is, holds or lies inside the output or input folder.

## Approaches

| Where the settings live | Trade-off |
|---|---|
| ComfyUI's Settings screen | `GET /settings` returns its values to anyone who can reach the server. Rejected. |
| Own popup and routes, keys staying in `user/__suaveplan` | More code. Chosen. |

Showing the stored private key after the password was offered and declined.

## Not protected

Previews in the temp folder and pictures in the input folder stay readable, and replacing a file does not wipe the old one from the drive.
