# Save Image upgrades and Debug node: design

Approved in conversation on 2026-12-05. The file layout below is format 1, which is now only read; the file written today is format 2, in [the folders, thumbnails and gallery design](2026-12-06-folders-thumbnails-gallery-design.md).

## SuavePlan Save Image

- Shows `Encryption: Enabled` when `public.key` exists, otherwise `Encryption: Disabled`. When disabled, saving stops with a message. It never writes an unencrypted picture.
- Takes pipes and strings like SuavePlan Prompt, with the same naming rules.
- `filename_prefix` defaults to `{{YYYY-MM-dd}}/ComfyUI_`. A linked string replaces it and is parsed the same way.
  - `{{name.key}}` looks up a connected value. Otherwise, an expression made of `YYYY MM dd HH mm ss` and separators is the local time (`MM` month, `mm` minutes). Anything else stays as written. Dates work here only.
  - Only a `/` typed in the box makes a folder: one inside a value becomes `_`, as do characters Windows forbids.
  - A trailing `_` is dropped before ComfyUI adds its own, giving `ComfyUI_00001_.png`.
  - Each part of the path is cut to 150 characters.
- `format`: `webp` (default; lossless off, quality 90, method 4), `png` (compression 4), `jpg` (quality 95, progressive off; no transparency).

## Preview

Added on 2026-12-05. `preview`, on by default, shows the picture as generated on the node.

- It is sent to the tab that queued the job as ComfyUI's live preview, so nothing unencrypted is written to disk.
- A node is shown one such picture, so a batch is laid out as a grid, no longer than 4096 on its longest side.
- It lasts until the page is reloaded, and returns when the node next runs.
- Turned off, a classic node drops its picture at once; a Nodes 2.0 node keeps it until the next run.
- The input is last, so values saved in earlier workflows stay in place.

Not chosen: ComfyUI's usual preview (writes an unencrypted PNG to the temp folder), and an own widget fed from the node's results (more code, and the picture stays in the job history).

## Workflow metadata

The picture and the workflow are encrypted together.

- PNG: text chunks, as the standard saver writes them.
- WebP: EXIF, laid out as ComfyUI reads it.
- JPEG: appended after the picture data. ComfyUI cannot read JPEG workflows and large ones do not fit in a JPEG.

Dropping an encrypted file on the canvas asks for the password if the key is locked. The server returns only the workflow, so the unencrypted picture never reaches the disk or the browser.

## Encrypted files are pictures of noise

Added on 2026-12-05. A saved file is a valid square PNG of colour noise, and its pixels are the encrypted picture. It replaces the bare `.sealed` file.

- Named like any PNG, with no `.sealed` or format part; ComfyUI's counter skips names already taken by ordinary pictures.
- Marker: an empty private PNG chunk, `spSl`, right after the header, so the chunk's name is bytes 37 to 40. The page reads it from a dropped file and SuavePlan Load Image lists the files that have it, whatever they are called.
- Copying the picture rather than the file, or a tool that strips extra chunks, removes the marker. Added on 2026-12-06: such a copy is still known by its pixels, if it is a square PNG, RGB or RGBA, no smaller than its pixels, whose data starts with `SPSEAL1:`. Any lossy re-save or resize still destroys it. A drop on empty canvas restores the workflow from a copy too: the page opens such a picture to read its first pixels, with colour conversion off, since a gamma chunk would otherwise change them.
- ComfyUI's ordinary Load Image lists these files too and loads the noise.
- Pixel bytes (format 1): `SPSEAL1:`, the length of the encrypted data (8 bytes), the data, random padding. Format 2 starts `SPSEAL2:` and holds a key tag, the sealed info, the sealed thumbnail and the sealed picture.
- My call: three bytes a pixel, so the side is the square root of a third of the size, rounded up. One byte a pixel would make large pictures too big for viewers and for Pillow's size limit.
- PNG because it is lossless. A site or tool that re-encodes or resizes the file destroys the picture.
- The size still shows roughly how large the encrypted data is, but not the shape of the picture.
- Several files dropped at once are uploaded by ComfyUI as ordinary pictures of noise; restoring takes one file.

Not chosen: noise in the picture's own dimensions (about 3 MB for 1024x1024 whatever the picture, and shows its shape).

## SuavePlan Locale

The pipe output is named `pipe` (was `locale`), as on SuavePlan Prompt. Templates written as `{{locale.country}}` become `{{pipe.country}}`.

## SuavePlan Debug

Takes pipes and strings like SuavePlan Prompt and lists every dot-notation key with its value on the node. Values that can't be used as text say so.

## Names

All nodes are titled "SuavePlan ...".

## Not included

Date codes in the prompt node, a Debug node output. (Thumbnails of encrypted files were added later.)
