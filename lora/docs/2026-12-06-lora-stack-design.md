# SuavePlan Lora Stack and Lora Apply: design

Asked for directly on 2026-12-06 and approved the same day ("Yes, build it") after the design below was shown.

## Lora Stack

A chainable list of LoRAs with a strength each. Output: `lora_stack`.

- `filter` (page only, not saved and not sent with a run): part of a path. It narrows every lora list on the node. Case does not matter, every space-separated word has to appear, and `/` and `\` count as the same. `none` is always listed, and a row's own pick stays listed so that it still shows.
- `enable_regex` (page only, off by default; added 2026-12-06 on request): with it on, the whole filter is one JavaScript pattern instead of words. Case does not matter, a space is just a space, and it is tested against the path written with `/` (so write `style/anime`). A pattern that is not valid lets every file through and the filter reads "filter (invalid regex)" until it is fixed. Switched off, the filter is words as before, so characters such as `.` or `|` mean nothing special.
- Rows of `lora` (a list of the files in the loras folder, `none` first) and `strength` (-10 to 10, step 0.01, default 1.0).
- There is always exactly one empty row (`none`, 1.0) at the bottom. Picking a lora there adds a new empty row under it. Setting any other row back to `none` removes it.
- `lora_stack` input (optional): a stack from another Lora Stack. The output is that stack followed by this node's rows, so stacks chain.

The rows are page widgets, because ComfyUI's growing inputs can only make sockets. Their state is kept in a hidden `loras` string, a JSON list of `{"lora", "strength"}` for the rows with a lora picked, as Prompt keeps `names`. It is what is saved with the workflow and what a run sends, and the rows are rebuilt from it when a workflow is loaded. The empty row is not in it.

The names come from `/models/loras` and are fetched again when ComfyUI's refresh (r) is pressed.

## Lora Apply

- `model` in, `model` out. Only the diffusion model is changed.
- `lora_stack_enabled` (default true): when off the model passes through untouched.
- `seed`: like Locale's (control after generate, below 0 so decrement wraps).
- `lora_stack` inputs that grow as stacks are connected. Like Prompt's, the empty socket reads `+` and a connected one shows the name of what feeds it (`lora_stack`, `lora_stack2`, ...; a renamed output of the Lora Stack gives its own name).
- One stack is applied per run: the one at `seed` modulo the number of connected stacks, counting from the top socket. Increment walks them in order, randomize picks at random. A single connected stack is always applied. A connected empty stack applies nothing, which makes a "no LoRA" choice.
- With nothing connected the model passes through.
- `enabled` output (added 2026-12-06 on request): true when a stack was applied, false when `lora_stack_enabled` is off or nothing is connected, so other nodes can follow what Apply did. A connected empty stack still counts as applied.
- Each entry is applied with ComfyUI's own Load LoRA (Model Only), which looks the name up in the loras folder (so a path that leaves it is refused) and skips a strength of 0.

## Approaches

- Rows as a page-built widget list kept in a hidden JSON string: chosen. The Autogrow input can only make sockets, and the hidden string is the pattern Prompt already uses.
- One node with the stacks built in, instead of two: passed over, since the asked-for Apply takes several stacks and chaining needs a stack on its own.
- All stacks applied one after the other: passed over; "different stacks fired off with each run" is read as one per run, chosen by the seed. Easy to change if that is not what was meant.
