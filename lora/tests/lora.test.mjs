import assert from 'node:assert/strict'
import { registerHooks } from 'node:module'
import { test } from 'node:test'

// stand-ins for the ComfyUI modules the page code imports
const STUBS = {
  '../../scripts/api.js': 'export const api = globalThis.api',
  '../../scripts/app.js': 'export const app = globalThis.app'
}
registerHooks({
  resolve: (specifier, context, next) =>
    specifier in STUBS
      ? { url: `data:text/javascript,${encodeURIComponent(STUBS[specifier])}`, shortCircuit: true }
      : next(specifier, context)
})

// what ComfyUI lists in the loras folder
let files = ['a.safetensors', 'Style\\Anime\\Ghibli.safetensors', 'style/film.safetensors', 'b.safetensors']
let extension
globalThis.api = { fetchApi: async () => ({ json: async () => files }) }
globalThis.app = { registerExtension: (added) => { extension = added } }

await import('../../web/lora.js')
await extension.setup()

// a new SuavePlan Lora Stack; change() is what ComfyUI does when a value is edited on the node
function node() {
  const added = {
    comfyClass: 'SuaveplanLoraStack',
    size: [300, 100],
    widgets: [{ name: 'loras', value: '[]', options: {} }],
    addWidget(type, name, value, callback, options) {
      const widget = { type, name, value, callback, options: { ...options } }
      this.widgets.push(widget)
      return widget
    },
    removeWidget(widget) { this.widgets.splice(this.widgets.indexOf(widget), 1) },
    computeSize() { return [200, 30 * this.widgets.length] },
    setSize(size) { this.size = size },
    setDirtyCanvas() {}
  }
  extension.nodeCreated(added)
  const widget = (name) => added.widgets.find((widget) => widget.name === name)
  return {
    node: added,
    widget,
    value: (name) => widget(name).value,
    names: () => added.widgets.map((widget) => widget.name),
    saved: () => JSON.parse(widget('loras').value),
    change(name, value) {
      widget(name).value = value
      widget(name).callback?.(value)
    }
  }
}

test('starts with the filter on top and one empty row, only the saved list being saved', () => {
  const { names, widget, value } = node()
  assert.deepEqual(names(), ['filter', 'enable_regex', 'loras', 'lora1', 'strength1'])
  for (const name of ['filter', 'enable_regex', 'lora1', 'strength1']) {
    assert.deepEqual([widget(name).serialize, widget(name).options.serialize], [false, false], name)
  }
  assert.deepEqual([widget('loras').hidden, widget('loras').options.hidden], [true, true])
  assert.deepEqual([value('filter'), value('enable_regex'), value('lora1'), value('strength1')], ['', false, 'none', 1])
  assert.equal(widget('enable_regex').type, 'toggle')
  const { min, max } = widget('strength1').options
  assert.deepEqual([min, max], [-10, 10])
})

test('picking a lora in the empty row adds another empty row', () => {
  const { change, names, value, saved } = node()
  change('lora1', 'a.safetensors')
  assert.deepEqual(names(), ['filter', 'enable_regex', 'loras', 'lora1', 'strength1', 'lora2', 'strength2'])
  assert.deepEqual([value('lora2'), value('strength2')], ['none', 1])
  assert.deepEqual(saved(), [{ lora: 'a.safetensors', strength: 1 }])
})

test('saves the strength with its lora, and the empty row not at all', () => {
  const { change, saved } = node()
  change('lora1', 'a.safetensors')
  change('strength1', -2.5)
  assert.deepEqual(saved(), [{ lora: 'a.safetensors', strength: -2.5 }])
  change('strength2', 7)
  assert.deepEqual(saved(), [{ lora: 'a.safetensors', strength: -2.5 }])
  change('lora2', 'b.safetensors')
  assert.deepEqual(saved(), [{ lora: 'a.safetensors', strength: -2.5 }, { lora: 'b.safetensors', strength: 7 }])
})

test('a row set back to none is removed, and the rows after it move up', () => {
  const { change, names, value, saved } = node()
  change('lora1', 'a.safetensors')
  change('lora2', 'b.safetensors')
  change('strength2', 0.5)
  change('lora1', 'none')
  assert.deepEqual(names(), ['filter', 'enable_regex', 'loras', 'lora1', 'strength1', 'lora2', 'strength2'])
  assert.deepEqual([value('lora1'), value('strength1'), value('lora2'), value('strength2')],
    ['b.safetensors', 0.5, 'none', 1])
  assert.deepEqual(saved(), [{ lora: 'b.safetensors', strength: 0.5 }])
})

test('the empty row at the bottom is never removed', () => {
  const { change, names } = node()
  change('lora1', 'none')
  assert.deepEqual(names(), ['filter', 'enable_regex', 'loras', 'lora1', 'strength1'])
})

test('the node is as tall as its rows, and as wide as it was', () => {
  const { node: added, change } = node()
  change('lora1', 'a.safetensors')
  assert.deepEqual(added.size, [300, added.computeSize()[1]])
  change('lora1', 'none')
  assert.deepEqual(added.size, [300, added.computeSize()[1]])
})

test('lists the loras folder with none first', () => {
  const { widget } = node()
  assert.deepEqual(widget('lora1').options.values, ['none', ...files])
})

test('the filter narrows every list: any case, every word, either slash', () => {
  const { change, widget } = node()
  change('lora1', 'a.safetensors')
  change('filter', 'STYLE anime')
  assert.deepEqual(widget('lora2').options.values, ['none', 'Style\\Anime\\Ghibli.safetensors'])
  change('filter', 'style/anime/ghibli')
  assert.deepEqual(widget('lora2').options.values, ['none', 'Style\\Anime\\Ghibli.safetensors'])
  change('filter', 'style/film')
  assert.deepEqual(widget('lora2').options.values, ['none', 'style/film.safetensors'])
  change('filter', 'style\\film')
  assert.deepEqual(widget('lora2').options.values, ['none', 'style/film.safetensors'])
  change('filter', 'nothing like it')
  assert.deepEqual(widget('lora2').options.values, ['none'])
})

test('without enable_regex a pattern is only words: its characters mean nothing', () => {
  const { change, widget } = node()
  change('filter', 'style.*film')
  assert.deepEqual(widget('lora1').options.values, ['none'])
  change('filter', 'anime|film')
  assert.deepEqual(widget('lora1').options.values, ['none'])
})

test('with enable_regex the filter is one pattern, in any case, on the path with forward slashes', () => {
  const { change, widget } = node()
  change('enable_regex', true)
  change('filter', '^STYLE/(anime|film)')
  assert.deepEqual(widget('lora1').options.values, ['none', 'Style\\Anime\\Ghibli.safetensors', 'style/film.safetensors'])
  change('filter', '^[ab]\\.safe')
  assert.deepEqual(widget('lora1').options.values, ['none', 'a.safetensors', 'b.safetensors'])
  // a space is just a space, not a separator of words
  change('filter', 'style anime')
  assert.deepEqual(widget('lora1').options.values, ['none'])
  change('filter', '')
  assert.deepEqual(widget('lora1').options.values, ['none', ...files])
})

test('a pattern that is not valid lets every file through and says so on the filter', () => {
  const { change, widget } = node()
  change('enable_regex', true)
  change('filter', '[')
  assert.deepEqual(widget('lora1').options.values, ['none', ...files])
  assert.equal(widget('filter').label, 'filter (invalid regex)')
  change('filter', 'film')
  assert.deepEqual(widget('lora1').options.values, ['none', 'style/film.safetensors'])
  assert.equal(widget('filter').label, 'filter')
})

test('turning enable_regex on or off filters the lists again', () => {
  const { change, widget } = node()
  change('filter', 'anime|film')
  change('enable_regex', true)
  assert.deepEqual(widget('lora1').options.values, ['none', 'Style\\Anime\\Ghibli.safetensors', 'style/film.safetensors'])
  change('enable_regex', false)
  assert.deepEqual(widget('lora1').options.values, ['none'])
  // words never make a pattern invalid
  change('filter', '[')
  change('enable_regex', true)
  assert.equal(widget('filter').label, 'filter (invalid regex)')
  change('enable_regex', false)
  assert.equal(widget('filter').label, 'filter')
})

test('a row keeps its pick under a pattern that would leave it out', () => {
  const { change, widget } = node()
  change('lora1', 'b.safetensors')
  change('enable_regex', true)
  change('filter', 'film$|film\\.')
  assert.deepEqual(widget('lora1').options.values, ['none', 'style/film.safetensors', 'b.safetensors'])
})

test('a row keeps its own pick in its list, and a cleared filter shows everything', () => {
  const { change, widget } = node()
  change('lora1', 'b.safetensors')
  change('filter', 'anime')
  assert.deepEqual(widget('lora1').options.values, ['none', 'Style\\Anime\\Ghibli.safetensors', 'b.safetensors'])
  change('filter', '')
  assert.deepEqual(widget('lora1').options.values, ['none', ...files])
})

test('a new row follows the filter', () => {
  const { change, widget } = node()
  change('filter', 'film')
  change('lora1', 'style/film.safetensors')
  assert.deepEqual(widget('lora2').options.values, ['none', 'style/film.safetensors'])
})

// ComfyUI puts a workflow's values in without telling the widgets, and then configures the node
test('builds its rows from the saved list when a workflow is loaded', () => {
  const { node: added, widget, names, value } = node()
  widget('loras').value = JSON.stringify([{ lora: 'a.safetensors', strength: 0.3 }, { lora: 'b.safetensors', strength: -4 }])
  added.onConfigure({})
  assert.deepEqual(names(), ['filter', 'enable_regex', 'loras', 'lora1', 'strength1', 'lora2', 'strength2', 'lora3', 'strength3'])
  assert.deepEqual(['lora1', 'strength1', 'lora2', 'strength2', 'lora3', 'strength3'].map(value),
    ['a.safetensors', 0.3, 'b.safetensors', -4, 'none', 1])
  assert.deepEqual(widget('lora3').options.values, ['none', ...files])
})

// ComfyUI's refresh (r) asks the extensions to update their lists
test('lists a new file after a refresh', async () => {
  const { widget } = node()
  const before = files
  files = [...files, 'new.safetensors']
  try {
    await extension.refreshComboInNodes()
    assert.deepEqual(widget('lora1').options.values, ['none', ...files])
  } finally {
    files = before
    await extension.refreshComboInNodes()
  }
})

test('a deleted node is left out of a refresh', async () => {
  const { node: added, widget } = node()
  added.onRemoved()
  const before = files
  files = [...files, 'new.safetensors']
  try {
    await extension.refreshComboInNodes()
    assert.deepEqual(widget('lora1').options.values, ['none', ...before])
  } finally {
    files = before
    await extension.refreshComboInNodes()
  }
})

test('leaves other nodes alone', () => {
  const other = { comfyClass: 'SuaveplanPrompt', widgets: [] }
  extension.nodeCreated(other)
  assert.deepEqual(other.widgets, [])
})
