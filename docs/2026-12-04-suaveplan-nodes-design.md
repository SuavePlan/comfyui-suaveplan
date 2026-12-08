# Suaveplan nodes: design

## Intent

Build prompts from named values coming out of other nodes, using `{{variables}}`. Anything that can't be resolved stays visible in the output, so it is easy to debug.

## Goals

- Two nodes in `custom_nodes/comfyui-suaveplan` that work in classic nodes and Nodes 2.0.
- Names register and deregister cleanly on connect, disconnect, rename, retitle, load and copy-paste.
- Nested lookups through a chain of nodes: `{{pipe3.pipe2.pipe1.something}}`.

## Not included

- Reading other packs' pipes (`BASIC_PIPE`, `PIPE_LINE`). Their values have no names to look up.
- Template logic such as conditions, defaults or filters.
- Naming a variable by renaming the prompt node's input. Names come from the source; the input labels are generated.

## Must never

- Blank out or mangle a variable it can't resolve.
- Stop a run because a variable is missing.

## Constraints

ComfyUI 0.47.2, frontend 1.59.15, the V3 Python node API, no new dependencies, no network requests.

## Approaches

| | How | Trade-off |
|---|---|---|
| **A (picked)** | ComfyUI's growing inputs (`Autogrow`) and dependent dropdown (`DynamicCombo`), browser code for naming only | ComfyUI maintains sockets and dropdowns in both renderers. Input slots have fixed internal ids and at most 100. |
| B | Own browser code for sockets and dropdowns | Full control, but load, copy-paste and both renderers become ours to maintain. |
| C | Python only, numbered inputs with typed names | No browser code, but no automatic naming and not "any number". |

A was the builder's pick, since the request described outcomes and not the how.

## Suaveplan Prompt

> Changed on 2026-12-06: `prefix`, `suffix` and `separator` were taken out, so only `prompt` is substituted and output. Joining parts is done by SuavePlan Concatenate (`concatenate/docs`). The rest of this section is as first written.

```
┌ Suaveplan Prompt ───────────────┐
│ ● locale               prompt ● │
│ ● style                  pipe ● │
│ ○ (next input)                  │
│ prefix    [ photo              ]│
│ prompt    [ someone from       ]│
│           [ {{locale.country}} ]│
│ suffix    [ {{style}}          ]│
│ separator [  ,                 ]│
└─────────────────────────────────┘
```

**Inputs**

- 0 to 100 connections of any type.
- `prefix` (one line), `prompt` (multi-line), `suffix` (one line), `separator` (default `" , "`). The first three are searched for variables, whether typed or fed by a link.

**Outputs**

- `prompt` (string): prefix, prompt and suffix after substitution, joined with the separator. Empty parts are skipped, so there is no stray separator.
- `pipe`: every connected input under its variable name, and nothing else.

## Variable names

1. The source output's label, if it has been renamed.
2. Otherwise the output's name. If that is only a type name (`STRING`, `INT`, `FLOAT`, `*`), the source node's title.
3. `.`, `{` and `}` become `_`.
4. Clashes get a number with no underscore, in socket order: `locale`, `locale2`, `locale3`. A name already ending in a number counts on from it: `pipe1`, `pipe2`. A numbered name never takes one that a source already has.

Names always reflect what is connected now. Disconnect the first `locale` and `locale2` becomes `locale`. The input labels show the current names.

Reroute nodes are followed to the real source. Inside a subgraph, an input wired from outside takes the subgraph input's name. A muted source contributes nothing, so its `{{...}}` stays as written.

**Renaming:** right-click gives "Rename output" on both Suaveplan nodes and on any node plugged into a Suaveplan Prompt. The built-in "Rename Slot" in classic nodes also works.

## Substitution

- `{{name}}` or `{{a.b.c}}`. Spaces inside the braces and around dots are ignored. Names are case-sensitive.
- Text, whole numbers, decimals and true/false are inserted.
- Anything else (a pipe itself, an image, a list, nothing) leaves `{{...}}` exactly as written. So does an unknown name.
- One pass: braces inside an inserted value are not expanded again.

## Suaveplan Locale

```
┌ Suaveplan Locale ───────────────┐
│                        locale ● │
│                     continent ● │
│                       country ● │
│                   nationality ● │
│ continent [ Europe            ▾]│
│ country   [ all               ▾]│
│ seed      [ 1234               ]│
└─────────────────────────────────┘
```

- `continent`: all, Africa, Asia, Europe, North America, Oceania, South America.
- `country`: `all` first, then that continent's countries A to Z. A continent starts on `all`, or on what was last picked for it.
- `seed`: used only with `all`. The country is number `seed` modulo the number of countries in that dropdown (A to Z, from 0), so incrementing or decrementing walks the list and wraps. It has the usual "control after generate" (fixed, increment, decrement, randomize) and takes an external seed. It may go below 0 so that decrement can wrap.
- Outputs: `locale` (pipe), `continent`, `country`, `nationality` (strings). The `continent` output is the chosen country's real continent, never `all`.
- The `locale` pipe holds `continent`, `country` and `nationality`.
- Countries: the 193 UN members plus Vatican City, Palestine, Taiwan and Kosovo. A country spanning two continents is listed under one (Russia: Europe, Turkey: Asia, Egypt: Africa).

## How names reach Python

The browser fills a hidden `names` field when you queue, for example `{"value0": "locale"}`. What the node shows is what runs, and a rename re-runs it. API-format exports carry the field. A hand-written API call without it falls back to `value0`, `value1`, and so on.

## Checks

- Unit tests for substitution, naming and the country data.
- A live check in a second ComfyUI on a spare port with its own user folder, so the running server and settings are untouched. Both renderers: connect, disconnect, rename, retitle, save and reload, copy-paste, a chain of three.
- Restart ComfyUI to pick up the pack.

## Left to the builder

File layout, which frontend hooks to use, and exact menu wording.
