# SuavePlan

ComfyUI nodes for building prompts from named values, choosing a country, an aspect ratio, a line of text or a LoRA stack by a seed, and saving pictures encrypted. They are all in the `suaveplan` category.

Written against ComfyUI 0.47.2 and its V3 node API.

## Install

Put this folder in `ComfyUI/custom_nodes/` and install what it needs into ComfyUI's Python:

```powershell
pip install -r requirements.txt
```

The only requirement is PyNaCl. Restart ComfyUI.

## Nodes

| Node | What it does |
|---|---|
| [Prompt](#suaveplan-prompt) | Fills `{{variables}}` in a prompt from the nodes connected to it |
| [Concatenate](#suaveplan-concatenate) | Joins strings with a separator |
| [Locale](#suaveplan-locale) | A country and its nationality, picked or chosen by the seed |
| [Any Aspect Ratio](#suaveplan-any-aspect-ratio) | Width, height and an empty latent for a ratio and a size |
| [Random Line](#suaveplan-random-line) | One line of a text, chosen by the seed |
| [Lora Stack](#suaveplan-lora-stack) | A list of LoRAs with a strength each |
| [Lora Apply](#suaveplan-lora-apply) | Applies one of several LoRA stacks to a model, chosen by the seed |
| [Mask Image Color](#suaveplan-mask-image-color) | Makes the pixels of one colour transparent |
| [Luminance Difference](#suaveplan-luminance-difference) | Shows where two pictures differ in brightness |
| [Load Image](#suaveplan-load-image) | Loads a picture, encrypted or not |
| [Save Image](#suaveplan-save-image) | Saves pictures encrypted to your public key |
| [Debug](#suaveplan-debug) | Shows every `{{variable}}` the connected nodes offer |

Where a node has a `seed`, it counts through the choices and wraps around, so `increment`, `decrement`, `fixed` and `randomize` in its `control_after_generate` all work.

### SuavePlan Prompt

<img src="docs/images/prompt.png" alt="SuavePlan Prompt with a Locale and a Random Line connected" width="800">

Write `{{name}}` in the prompt and the value of the node called `name` is put in its place. In the picture the prompt `a {{pipe.nationality}} portrait, {{line}}` comes out as `a Japanese portrait, golden hour`.

- **Inputs:** any number of connections of any type (the socket at the bottom is always free), and the `prompt` box.
- **Outputs:** `prompt`, the text with its variables filled in, and `pipe`, every connected value under its variable name.

How a connection is named:

1. The label of the output it comes from, if it has been renamed. Right-click a node and choose "Rename output".
2. Otherwise the output's name. If that is only a type (`STRING`, `INT`, `FLOAT`), the title of the node.
3. `.`, `{` and `}` become `_`, and a name that is already taken gets a number: `line`, `line2`.

The labels on the sockets show the names as they stand. Reroutes are followed to the real source.

A pipe holds several values, so `{{pipe.nationality}}` reaches into it, and pipes can be nested: `{{a.b.c}}`. Spaces inside the braces are ignored and names are case-sensitive. Only text and numbers can be put into a prompt. Anything else, and any name that isn't found, is left as written, so a mistake shows in the output.

### SuavePlan Concatenate

<img src="docs/images/concatenate.png" alt="SuavePlan Concatenate joining three strings" width="800">

- **Inputs:** any number of strings, and `separator`, which starts as `, `.
- **Output:** the strings joined by the separator, in the order of the sockets.

Empty strings are left out, so they leave no stray separator. A string of spaces is not empty, and is kept.

### SuavePlan Locale

<img src="docs/images/locale.png" alt="SuavePlan Locale" width="640">

- **Inputs:** `continent` (all, Africa, Antarctica, Asia, Europe, North America, Oceania, South America), `country` (`all`, then that continent's countries from A to Z) and `seed`.
- **Outputs:** `pipe` with `continent`, `country` and `nationality` in it, and each of the three on its own.

With `country` on `all`, the seed counts through the countries of the continent. The expanded list can change the country picked by a saved seed. The list covers ISO 3166-1 countries and territories, Kosovo, and the four UK constituent countries. The nationality output is empty for entries without a single local demonym.

### SuavePlan Any Aspect Ratio

<img src="docs/images/aspect_ratio.png" alt="SuavePlan Any Aspect Ratio" width="520">

- **Inputs:** `x` and `y`, a list of the standard ratios above them that fills them in, `megapixels` (1.0 is 1024 x 1024), `multiple` (width and height are rounded to a multiple of it) and an optional `image`.
- **Outputs:** `pipe` (`aspect_ratio`, `x`, `y`, `multiple`, `width`, `height`, `megapixels`), `width`, `height`, `megapixels` of the size as rounded, and an empty `latent_image` of that size.

Connect an `image` and the standard ratio closest to it is used instead of `x` and `y`, and fills them in. A picture turned on its side gives the turned ratio.

### SuavePlan Random Line

<img src="docs/images/random_line.png" alt="SuavePlan Random Line" width="640">

- **Inputs:** `text`, one choice to a line, and `seed`.
- **Output:** the line the seed lands on, counting through the lines and wrapping around.

Empty lines and lines of spaces are left out. With no lines the output is empty.

### SuavePlan Lora Stack

<img src="docs/images/lora_stack.png" alt="SuavePlan Lora Stack with two LoRAs" width="480">

- **Inputs:** the rows on the node, each a LoRA and a strength, and an optional `lora_stack`.
- **Output:** `lora_stack`, the connected stack followed by this node's rows.

Connect a stack to add to it.

### SuavePlan Lora Apply

<img src="docs/images/lora_apply.png" alt="SuavePlan Lora Apply with two stacks connected" width="700">

- **Inputs:** `model`, `lora_stack_enabled`, `seed`, and any number of `lora_stack` connections.
- **Outputs:** `model` with the stack applied, and `enabled`, on when a stack was applied.

The seed counts through the connected stacks from the top and wraps around, and the chosen stack's LoRAs are applied to the model one after another. With `lora_stack_enabled` off, or no stack connected, the model passes through and `enabled` is off. Only the model is patched, not the CLIP.

### SuavePlan Mask Image Color

Makes every pixel of one colour transparent, such as a plain white or green background.

- **Inputs:** `image`, `color`, and `tolerance`: how far red, green and blue may each be from the colour, from 0 (that exact colour only) to 255. It starts at 10.
- **Outputs:** `image`, now with transparency, and `mask`, which marks the transparent pixels.

The colour can be typed in any of these ways:

| As | For example |
|---|---|
| A name | `red`, `white`, `cornflower blue` |
| Hex | `#ff0000`, `#f00`, `ff0000`, `0xff0000` |
| Red, green and blue | `255, 0, 0`, `255 0 0`, `(255, 0, 0)`, `rgb(255, 0, 0)` |
| Percentages or fractions | `100%, 0%, 0%`, `1.0, 0.0, 0.0` |
| Hue | `hsl(0, 100%, 50%)`, `hsv(0, 100%, 100%)` |

Names are the web's, so `green` is the darker `#008000` and `lime` is the pure `#00ff00`. An alpha in the colour is ignored. Save as PNG or WebP to keep the transparency, as JPG has none.

### SuavePlan Luminance Difference

Shows where two pictures differ in brightness: black where they match, and whiter the more they differ.

- **Inputs:** `image1`, `image2`, and `invert`, which turns it round so that a match is white.
- **Output:** `image`, in grey.

Brightness is as the eye sees it, so two colours that look equally bright count as the same. `image2` is resized to the size of `image1`, with its edges cropped first if the shapes differ. Transparency is ignored. One picture can be compared with each picture of a batch.

### SuavePlan Load Image

<img src="docs/images/load_image.png" alt="SuavePlan Load Image" width="420">

- **Input:** a picture from the input folder, or one uploaded from the node.
- **Outputs:** `IMAGE` and `MASK`, as in ComfyUI's Load Image.

An encrypted picture can be chosen like any other once the private key is [unlocked](#keys-and-the-gallery). It is decrypted in memory and nothing readable is written.

### SuavePlan Save Image

<img src="docs/images/save_image.png" alt="SuavePlan Save Image" width="520">

- **Inputs:** `images`, any number of connections for `{{variables}}`, `filename_prefix`, `format` with its settings (webp, png or jpg), `preview` and `hide_file_names`.
- **Output:** none. It saves to the output folder.

Each picture is encrypted to your public key and saved as a PNG of noise. Without a public key nothing is saved, and the node stops with a message: it never writes an unencrypted picture.

- `filename_prefix` takes `{{variables}}` from the connected nodes, and dates made of `YYYY`, `MM`, `dd`, `HH`, `mm` and `ss`. The default is `{{YYYY-MM-dd}}/ComfyUI_`.
- `preview` shows the picture on the node before it is encrypted. It is sent from memory and not written to the temp folder.
- `hide_file_names` names each file by a hash, so that its name says nothing. The real name is kept inside the file, and decrypting a folder gives it back.

### SuavePlan Debug

<img src="docs/images/debug.png" alt="SuavePlan Debug listing the values of a Locale and a Random Line" width="800">

- **Inputs:** any number of connections of any type.
- **Output:** none. It shows the result on the node.

Each line is a `name = value` that a `{{name}}` could reach, with nested values written as `pipe.nationality`. A value that can't be put into a prompt shows as `(not usable as text)`. Connect it to the same nodes as a Prompt to see what that Prompt has to work with.

## Keys and the gallery

Save Image encrypts to a public key, and the matching private key is needed to open a picture. The key button in the top bar opens a window to manage them. It is red while the private key is locked and green while it is open.

- **Session:** unlock with the password, lock again, and choose when it locks by itself: after a number of minutes, when all tabs are closed, or when ComfyUI restarts (the default). An unlocked key is only held in memory.
- **Keys:** generate a pair, import a private key, change the password, or set a public key. A generated private key is shown once, to back up. It is stored locked by a password in `ComfyUI/user/__suaveplan/`, and the page is never sent it. A forgotten password can't be recovered: the pictures stay encrypted, and the folder has to be deleted by hand to start again.
- **Folder:** encrypt or decrypt the pictures, videos and audio already in a folder and its subfolders. Encrypting needs only the public key, so it works while locked too. Decrypting needs the key unlocked. It works on an editable list of file types (pictures, video and audio to start with, never models or code) and skips files over a size limit. Decrypting asks for the password again. It refuses folders where it could do damage: the keys, the models, ComfyUI's install and user folders, system folders, a home folder itself and the top of a drive.

While the key is unlocked, the picture button next to it opens the gallery: thumbnails of everything in the output folder and its subfolders. A thumbnail is kept inside each encrypted picture and video (a video's is its first frame), so a folder is shown without decrypting the files in full. A picture or video is decrypted in full, in memory, when it is chosen, and from there it can open its workflow or be deleted. Audio files show a speaker icon, play, and can open their workflow or be deleted. Whether a format plays depends on the browser. A video encrypted before videos had thumbnails is also decrypted to make one, when its tile is first shown.

Not protected: pictures in the input folder and previews in the temp folder stay readable, replacing a file does not wipe the old one from the drive, and folder names, sizes and dates are not hidden.

## Tests

```powershell
python tests/run_tests.py
```

runs the Python tests and the page code's Node tests. Name a folder to run just that one, for example `python tests/run_tests.py prompt`. The design behind each node is in its folder's `docs/`, and the pack-wide notes are in [docs](docs).
