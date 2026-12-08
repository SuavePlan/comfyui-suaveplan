# SuavePlan Concatenate: design

Asked for directly on 2026-12-06, together with taking `prefix`, `suffix` and `separator` out of the Prompt node: what they did is now done by this node, fed by the Prompt node and any other strings.

## Inputs

- A growing set of string sockets (0 to 100, ComfyUI's `Autogrow`). Each is a socket only, with no text box. The empty one shows `+` and a connected one the name of what feeds it, as on the Prompt node.
- `separator`: one line, default `", "`.

## Output

- `string`: the connected strings in socket order, with the separator between them.

## Behaviour

- Empty strings are left out, so there is no stray separator, as the Prompt node did with an empty prefix or suffix. Strings of spaces are kept.
- The separator is used as typed, spaces and all.
- With no strings connected, `string` is an empty string.
- `{{variables}}` are not filled in here; the Prompt node does that.

## Prompt node

`prefix`, `suffix` and `separator` are gone, and `prompt` is substituted on its own. A workflow saved before has its widget values by position, so it loads with the wrong text in the boxes that remain; there was no migration, since the user folder held no saved workflows.

## Approaches

One sensible way: a Python node on ComfyUI's growing inputs, which the Prompt node already uses, and the page code that keeps their sockets in order and names them, with the node added to its list. A fixed number of string boxes, as ComfyUI's own concatenate node has, was passed over because the number was to be dynamic.
