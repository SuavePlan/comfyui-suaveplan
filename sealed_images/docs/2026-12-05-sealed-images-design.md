# Encrypted images: design

Approved in conversation on 2026-12-05. Superseded in part by [the Save Image upgrades design](2026-12-05-save-image-upgrades-design.md), which made the file a PNG of noise, and by [the folders, thumbnails and gallery design](2026-12-06-folders-thumbnails-gallery-design.md), which added format 2.

## Intent

Keep pictures encrypted on disk with a libsodium sealed box, with the private key locked by a password.

## What it does

- Keys live in `ComfyUI/user/__suaveplan/`, a folder ComfyUI never serves over HTTP.
  - `public.key`: base64 public key.
  - `private.key`: base64 of the Argon2id salt followed by the private key in a SecretBox.
- The key popup creates them, or locks an existing base64 private key. It replaced `make_keys.py`, which did the same from a terminal.
- **SuavePlan Save Image** seals the whole picture, workflow metadata included, and writes it in the output folder as a PNG of noise (not `<name>.png.sealed`, as first designed). It needs only the public key.
- **SuavePlan Load Image** lists the encrypted files in the input folder (the ones that carry the marker, whatever they are called) and gives the same image and mask as the standard loader. It needs the private key unlocked.
- An **Unlock key / Lock key** button on the load node asks for the password and sends it to the server. The opened key stays in memory until locked or restarted.

## Approaches

| Where the key goes | Trade-off |
|---|---|
| Node input | Saved in workflows, history and the metadata of saved pictures. Rejected. |
| ComfyUI setting | `GET /settings` returns it to anyone who can reach the server. Rejected. |
| Server-only key file, unlocked from the UI | Needs a small script and a button. Chosen. |

A password in an environment variable or launch option was rejected: it stays there in plain text.

## What it does not protect against

- While unlocked, anyone who can reach the server can queue a load and look at the result.
- Custom nodes share the Python process, so a malicious one could read the opened key or the password.
- Plain HTTP sends the password readably. Use the same machine, or HTTPS.
- A forgotten password cannot be recovered.
- Nodes downstream of the loader see an ordinary image and may write it unencrypted.

## Not included

An upload button, animated WebP, and encrypting files made outside ComfyUI. Thumbnails and locking after inactivity were left out at first and added later.

## Dependency

`PyNaCl`, listed in the pack's `requirements.txt`.
