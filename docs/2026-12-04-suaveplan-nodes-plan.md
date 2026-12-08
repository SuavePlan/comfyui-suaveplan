# Suaveplan Nodes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Two ComfyUI nodes: a prompt builder with `{{variables}}` over any number of named inputs, and a locale picker.

**Architecture:** V3 Python nodes use ComfyUI's `Autogrow` inputs and `DynamicCombo` dropdown. One browser extension names the inputs, passes those names to Python in a hidden `names` field, and adds "Rename output".

**Tech Stack:** Python (`comfy_api.latest`), plain ES modules, `unittest`, `node --test`.

**Spec:** `docs/2026-12-04-suaveplan-nodes-design.md`

## Global Constraints

- Pack root is `custom_nodes/comfyui-suaveplan`; paths below are relative to it.
- ComfyUI 0.47.2, frontend 1.59.15. No new dependencies, no network requests.
- Works in classic nodes and Nodes 2.0.
- Node ids `SuaveplanPrompt`, `SuaveplanLocale`; display names `Suaveplan Prompt`, `Suaveplan Locale`; category `suaveplan`; pipe type `SUAVEPLAN_PIPE`.
- Separator default `" , "`. Clashes are `locale`, `locale2`, `locale3`.
- The folder is not a git repository: no commit steps.
- Python tests, from the ComfyUI root: `.venv\Scripts\python.exe -m unittest discover -s custom_nodes\comfyui-suaveplan\tests -v`

## Review Focus

1. Disconnecting a lower input while higher ones stay connected: links slide down, and labels and names follow the links (Task 6).
2. Save and reload, and copy-paste: links, names, renamed outputs, continent and country survive (Task 6).
3. An API prompt with no `names` field runs and uses slot ids (Task 3).
4. A source renamed to `my.style{1}` or to blanks: cleaned up, never an empty variable name (Task 4).
5. A reroute or a subgraph between source and prompt node: the name still comes from the real source (Task 6).

---

### Task 1: Substitution

**Files:** Create `templating.py`, `tests/load_pack.py`, `tests/test_templating.py`

**Interfaces:** Produces `templating.substitute(text: str, variables: Mapping) -> str`, and `load_pack.suaveplan`, the pack as an importable package for tests (a bare module with `__path__` set to the pack root; ComfyUI root added to `sys.path`).

- [ ] **Step 1: Write the failing tests**

```python
VARS = {"pipe3": {"pipe2": {"pipe1": {"something": "deep"}}}, "locale": {"country": "Japan"},
        "n": 3, "f": 1.5, "b": True, "items": [1], "none": None, "braces": "{{n}}"}

class SubstituteTest(unittest.TestCase):
    def test_nested(self):
        self.assertEqual(substitute("{{pipe3.pipe2.pipe1.something}}", VARS), "deep")

    def test_spaces_inside_braces(self):
        self.assertEqual(substitute("{{ locale . country }}", VARS), "Japan")

    def test_scalars(self):
        self.assertEqual(substitute("{{n}} {{f}} {{b}}", VARS), "3 1.5 True")

    def test_unresolved_stays_as_written(self):
        for text in ["{{missing}}", "{{locale}}", "{{locale.city}}", "{{n.x}}", "{{items}}",
                     "{{none}}", "{{Locale.country}}", "{{}}", "{{locale..country}}"]:
            self.assertEqual(substitute(text, VARS), text)

    def test_single_pass(self):
        self.assertEqual(substitute("{{braces}}", VARS), "{{n}}")

    def test_extra_braces_are_kept(self):
        self.assertEqual(substitute("{{{n}}}", VARS), "{3}")
```

- [ ] **Step 2: Run, expect failure** (`templating` does not exist)
- [ ] **Step 3: Implement `substitute`.** Match `\{\{([^{}]*)\}\}`, split on `.`, strip each part, walk mappings; replace only with `str`, `bool`, `int` or `float`, otherwise return the match unchanged.
- [ ] **Step 4: Run, expect all pass**

### Task 2: Countries

**Files:** Create `countries.py`, `tests/test_countries.py`

**Interfaces:** Produces `CONTINENTS: dict[str, dict[str, str]]` (continent to `{country: nationality}`, keys in order Africa, Asia, Europe, North America, Oceania, South America) and `pick_country(continent: str, country: str, seed: int) -> tuple[str, str, str]` returning (continent, country, nationality). `continent` may be `"all"`, `country` may be `"random"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_counts(self):
    self.assertEqual({name: len(c) for name, c in CONTINENTS.items()},
                     {"Africa": 54, "Asia": 49, "Europe": 45, "North America": 23, "Oceania": 14, "South America": 12})
    self.assertEqual(len({name for c in CONTINENTS.values() for name in c}), 197)

def test_spot_checks(self):
    for continent, country, nationality in [
        ("Europe", "Russia", "Russian"), ("Asia", "Turkey", "Turkish"), ("Africa", "Egypt", "Egyptian"),
        ("Europe", "Netherlands", "Dutch"), ("Asia", "Taiwan", "Taiwanese"), ("Europe", "Kosovo", "Kosovar"),
        ("Asia", "Palestine", "Palestinian"), ("Europe", "Vatican City", "Vatican")]:
        self.assertEqual(CONTINENTS[continent][country], nationality)

def test_random_is_seeded_and_stays_in_continent(self):
    self.assertEqual(pick_country("Europe", "random", 7), pick_country("Europe", "random", 7))
    picks = {pick_country("Europe", "random", seed)[1] for seed in range(200)}
    self.assertGreater(len(picks), 20)
    self.assertLessEqual(picks, set(CONTINENTS["Europe"]))

def test_all_reports_the_real_continent(self):
    for seed in range(50):
        continent, country, nationality = pick_country("all", "random", seed)
        self.assertEqual(CONTINENTS[continent][country], nationality)

def test_chosen_country_ignores_seed(self):
    self.assertEqual(pick_country("Europe", "France", 1), ("Europe", "France", "French"))
    self.assertEqual(pick_country("Europe", "France", 999), ("Europe", "France", "French"))
    self.assertEqual(pick_country("all", "Japan", 0), ("Asia", "Japan", "Japanese"))
```

- [ ] **Step 2: Run, expect failure**
- [ ] **Step 3: Implement.** 193 UN members plus Vatican City, Palestine, Taiwan, Kosovo, ASCII names, each continent A to Z. Random pick is `random.Random(seed).choice` over the sorted names.
- [ ] **Step 4: Run, expect all pass**

### Task 3: Nodes

**Files:** Create `prompt_node.py`, `locale_node.py`, `__init__.py`, `tests/test_nodes.py`

**Interfaces:**
- Consumes: `substitute`, `CONTINENTS`, `pick_country`.
- Produces: `prompt_node.SuaveplanPipe = io.Custom("SUAVEPLAN_PIPE")`; `SuaveplanPrompt`, `SuaveplanLocale`; `WEB_DIRECTORY = "./web"`.

Prompt schema: `Autogrow` id `inputs` (`AnyType` template, prefix `value`, min 0, max 100); strings `prefix`, `prompt` (multiline, `dynamic_prompts=False`), `suffix`, `separator`; `names` (optional, `socketless=True`, default `""`). Outputs `prompt`, `pipe`.
`execute(cls, inputs, prefix, prompt, suffix, separator, names="")`.

Locale schema: `DynamicCombo` id `continent`, options `all` and the six continents, each holding a `country` combo (`random` first, default `random`); `seed` Int with `control_after_generate`. Outputs `locale`, `continent`, `country`, `nationality`.
`execute(cls, continent: dict, seed: int)`, where `continent` is `{"continent": ..., "country": ...}`.

- [ ] **Step 1: Write the failing tests**

```python
def test_prompt_substitutes_and_joins(self):
    out = SuaveplanPrompt.execute(inputs={"value0": {"country": "Japan"}, "value1": "film"},
        prefix="photo", prompt="from {{l.country}}", suffix="{{style}}", separator=" , ",
        names='{"value0": "l", "value1": "style"}')
    self.assertEqual(out.args, ("photo , from Japan , film", {"l": {"country": "Japan"}, "style": "film"}))

def test_empty_parts_are_skipped(self):
    out = SuaveplanPrompt.execute(inputs={}, prefix="", prompt="a", suffix="", separator=" , ")
    self.assertEqual(out.args[0], "a")

def test_without_names_uses_slot_ids(self):
    out = SuaveplanPrompt.execute(inputs={"value0": "x"}, prefix="", prompt="{{value0}}", suffix="", separator=" , ")
    self.assertEqual(out.args[0], "x")

def test_nested_through_a_chain(self):
    def node(inputs, names, prompt=""):
        return SuaveplanPrompt.execute(inputs=inputs, prefix="", prompt=prompt, suffix="",
                                       separator=" , ", names=json.dumps(names)).args
    pipe1 = node({"value0": "deep"}, {"value0": "something"})[1]
    pipe2 = node({"value0": pipe1}, {"value0": "pipe1"})[1]
    pipe3 = node({"value0": pipe2}, {"value0": "pipe2"})[1]
    self.assertEqual(node({"value0": pipe3}, {"value0": "pipe3"}, "{{pipe3.pipe2.pipe1.something}}")[0], "deep")

def test_locale_outputs(self):
    out = SuaveplanLocale.execute(continent={"continent": "Europe", "country": "France"}, seed=0)
    self.assertEqual(out.args, ({"continent": "Europe", "country": "France", "nationality": "French"},
                                "Europe", "France", "French"))

def test_pack_loads_like_comfyui(self):
    spec = importlib.util.spec_from_file_location("suaveplan_loaded", PACK / "__init__.py",
                                                  submodule_search_locations=[str(PACK)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    extension = asyncio.run(module.comfy_entrypoint())
    nodes = asyncio.run(extension.get_node_list())
    schemas = {node.GET_SCHEMA().node_id: node for node in nodes}
    self.assertEqual(module.WEB_DIRECTORY, "./web")
    self.assertEqual(schemas["SuaveplanPrompt"].RETURN_NAMES, ["prompt", "pipe"])
    self.assertEqual(schemas["SuaveplanLocale"].RETURN_NAMES, ["locale", "continent", "country", "nationality"])
```

- [ ] **Step 2: Run, expect failure**
- [ ] **Step 3: Implement.** `pipe = {names.get(slot, slot): value}`; join the non-empty substituted `prefix`, `prompt`, `suffix` with `separator`.
- [ ] **Step 4: Run all Python tests, expect all pass**

### Task 4: Naming rules

**Files:** Create `web/naming.js`, `tests/naming.test.mjs`

**Interfaces:** Produces `baseName(slot: {label?, name, type}, title: string): string` and `uniqueNames(bases: string[]): string[]`. ComfyUI imports every `.js` in `web/`, so this module must have no side effects.

- [ ] **Step 1: Write the failing tests**

```js
test('a renamed label wins', () => assert.equal(baseName({ label: 'l', name: 'locale', type: 'SUAVEPLAN_PIPE' }, 'x'), 'l'))
test('a real output name is used', () => assert.equal(baseName({ name: 'locale', type: 'SUAVEPLAN_PIPE' }, 'x'), 'locale'))
test('a type-only name gives the title', () => assert.equal(baseName({ name: 'STRING', type: 'STRING' }, 'style'), 'style'))
test('dots and braces become underscores', () => assert.equal(baseName({ label: 'my.style{1}', name: 'a', type: 'STRING' }, 't'), 'my_style_1_'))
test('blank never gives an empty name', () => assert.equal(baseName({ label: '  ', name: 'STRING', type: 'STRING' }, ' '), 'value'))
test('clashes are numbered', () => assert.deepEqual(uniqueNames(['locale', 'locale', 'locale']), ['locale', 'locale2', 'locale3']))
test('a number never takes a real name', () => assert.deepEqual(uniqueNames(['locale', 'locale', 'locale2']), ['locale', 'locale3', 'locale2']))
```

- [ ] **Step 2: Run `node --test tests/naming.test.mjs`, expect failure**
- [ ] **Step 3: Implement both functions**
- [ ] **Step 4: Run again, expect 7 passing**

### Task 5: Browser extension

**Files:** Create `web/suaveplan.js`

**Interfaces:** Consumes `baseName`, `uniqueNames`; node ids above; autogrow inputs named `inputs.valueN`; the `names` widget. `names` is JSON `{"valueN": name}`.

- [ ] **Step 1: Naming.** For each connected autogrow input in socket order, find the source: follow `graph.getLink(input.link)`, pass through `Reroute` nodes, and for origin id `-10` use the subgraph input `graph.inputs[origin_slot]`. Apply `baseName` then `uniqueNames`.
- [ ] **Step 2: Hidden field.** On each prompt node, hide `names` and set `serializeValue` to return the freshly computed JSON.
- [ ] **Step 3: Labels.** A refresh over every prompt node in the root graph and all subgraphs sets each input label to its variable name, or `+` when unconnected, writing only on change. Schedule it with `requestAnimationFrame` (after core's Autogrow compaction) from `onConnectionsChange`, `afterConfigureGraph` and the api `graphChanged` event.
- [ ] **Step 4: Rename menu** through `getNodeMenuItems`: one `Rename output: <current>` per output on Suaveplan nodes, and on other nodes per output that feeds a prompt node. Ask with `app.extensionManager.dialog.prompt`; cancel changes nothing, blank restores the default; wrap in `graph.beforeChange()` / `afterChange()`, then refresh.
- [ ] **Step 5: Run `node --check web/suaveplan.js`, expect no output**

### Task 6: Live verification

- [ ] **Step 1:** Start a second ComfyUI on port 8199 with `--cpu`, scratch user, input, output, temp and database paths, and only this pack (`--disable-all-custom-nodes --whitelist-custom-nodes comfyui-suaveplan`). The user's server on 8188 is not touched.
- [ ] **Step 2:** In Nodes 2.0, then classic, check: pack loads with no console errors; connect and disconnect update labels; disconnecting input 1 of 3 keeps names with their links; two locale nodes give `locale`, `locale2`; renaming to `l` updates the label; retitling a Text node updates its name; reroute; subgraph; continent change filters countries; `names` field is not visible.
- [ ] **Step 3:** Queue Locale, three chained prompt nodes and Preview as Text; the output resolves `{{pipe3.pipe2.pipe1.something}}` and `{{l.country}}`, and leaves `{{nope}}`.
- [ ] **Step 4:** Save, reload and copy-paste; recheck names and queue again.
- [ ] **Step 5:** Stop the second server and remove its temporary launch config.

## Change after execution (2026-12-05)

The country entry `random` became `all`: the pick is `sorted names[seed % count]`, not `random.Random(seed).choice`, and the seed minimum is below zero. The design doc has the current behaviour.
