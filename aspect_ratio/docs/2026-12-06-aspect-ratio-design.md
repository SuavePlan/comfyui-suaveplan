# SuavePlan Any Aspect Ratio: design

Approved in conversation on 2026-12-06.

## Inputs

- `aspect_ratio`: a list of standard ratios (1:1, 3:2, 2:3, 4:3, 3:4, 5:4, 4:5, 16:9, 9:16, 21:9, 9:21, custom). Picking one fills in `x` and `y`; picking `custom` changes nothing.
- `x`, `y`: whole numbers, both 1 by default. After an edit or a load the list shows the ratio with exactly those two numbers, otherwise `custom`.
- `megapixels`: 1.0 by default, 0.1 to 16. 1 megapixel is 1024 x 1024.
- `multiple`: 8 by default, 8 to 128 in steps of 8. Width and height are rounded to it, and are never less than it.
- `image`: optional. See below.

## With a picture connected

Approved in conversation on 2026-12-06.

- When the node runs, the ratio in the list closest to the picture's shape is used instead of `x` and `y`. A tall picture is matched the same way as a wide one. `megapixels` and `multiple` still apply, and the pipe reports the ratio used.
- After the run the page fills that ratio into `x`, `y` and the list. The page cannot know it before.
- Without a picture (none connected, or its source bypassed) `x` and `y` are used and nothing is filled in.
- `x` and `y` are inputs, so filling in different numbers makes the next run redo this node and what follows it, once.

## Outputs

- `pipe`: `aspect_ratio` (as "16:9", from `x` and `y`), `x`, `y`, `multiple`, `width`, `height`, `megapixels`.
- `width`, `height`: the arithmetic of ComfyUI's Resolution Selector.
- `megapixels`: the size after rounding, to three places, not the number typed.
- `latent_image`: one empty latent, made by Empty Latent Image, which samplers adapt to other models. No batch size.

## Approaches

- The list lives in the page and only fills `x` and `y` (chosen): it is not saved or sent, so API runs use `x` and `y`, and saved values stay in place.
- The list as a node input that Python reads: it would override `x` and `y`, including linked ones.
- Extending ComfyUI's Resolution Selector: it is core code, and has no `x`, `y`, pipe or latent.

For the ratio a picture picks:

- Filled into `x`, `y` and the list after the run (chosen): the node shows what it used, at the cost of that one repeat.
- Leaving the typed numbers alone: no repeat, but the node shows a ratio it did not use.
- Sending stand-in values for `x` and `y` while a picture is connected, to avoid the repeat: a bypassed picture source would then run the stand-ins instead of what the node shows.
