import assert from 'node:assert/strict'
import { registerHooks } from 'node:module'
import { test } from 'node:test'

// a stand-in for the ComfyUI module the page code imports
const STUBS = { '../../scripts/app.js': 'export const app = globalThis.app' }
registerHooks({
  resolve: (specifier, context, next) =>
    specifier in STUBS
      ? { url: `data:text/javascript,${encodeURIComponent(STUBS[specifier])}`, shortCircuit: true }
      : next(specifier, context)
})

let extension
globalThis.app = { registerExtension: (added) => { extension = added } }

await import('../../web/aspect.js')

// a new SuavePlan Any Aspect Ratio node; change() is what ComfyUI does when a value is edited on the node
function node() {
  const added = {
    comfyClass: 'SuaveplanAspectRatio',
    widgets: ['x', 'y', 'megapixels', 'multiple'].map((name) => ({ name, value: 1, options: {} })),
    addWidget(type, name, value, callback, options) {
      const widget = { type, name, value, callback, options }
      this.widgets.push(widget)
      return widget
    }
  }
  extension.nodeCreated(added)
  const widget = (name) => added.widgets.find((widget) => widget.name === name)
  return {
    node: added,
    widget,
    value: (name) => widget(name).value,
    change(name, value) {
      widget(name).value = value
      widget(name).callback?.(value)
    }
  }
}

test('puts the list above x, neither saved with the workflow nor sent with the prompt', () => {
  const { node: added, widget } = node()
  assert.deepEqual(added.widgets.map((widget) => widget.name), ['aspect_ratio', 'x', 'y', 'megapixels', 'multiple'])
  const list = widget('aspect_ratio')
  assert.deepEqual([list.serialize, list.options.serialize], [false, false])
  assert.deepEqual(list.options.values,
    ['1:1', '3:2', '2:3', '4:3', '3:4', '5:4', '4:5', '16:9', '9:16', '21:9', '9:21', 'custom'])
  assert.equal(list.value, '1:1')
})

test('fills in x and y when a ratio is picked', () => {
  const { change, value } = node()
  change('aspect_ratio', '16:9')
  assert.deepEqual([value('x'), value('y')], [16, 9])
})

test('changes nothing when custom is picked', () => {
  const { change, value } = node()
  change('aspect_ratio', '3:2')
  change('aspect_ratio', 'custom')
  assert.deepEqual([value('x'), value('y'), value('aspect_ratio')], [3, 2, 'custom'])
})

test('shows the ratio with exactly the edited numbers, otherwise custom', () => {
  const { change, value } = node()
  change('x', 7)
  assert.equal(value('aspect_ratio'), 'custom')
  change('x', 4)
  change('y', 3)
  assert.equal(value('aspect_ratio'), '4:3')
  // the same shape, but not the numbers in the list
  change('x', 8)
  change('y', 6)
  assert.equal(value('aspect_ratio'), 'custom')
})

// ComfyUI puts a workflow's values in without telling the widgets, and then configures the node
test('shows what matches the numbers a workflow brings', () => {
  const { node: added, widget, value } = node()
  widget('x').value = 9
  widget('y').value = 16
  added.onConfigure({})
  assert.equal(value('aspect_ratio'), '9:16')
})

// with a picture connected the node picks the ratio when it runs
test('fills in the ratio a run picked', () => {
  const { node: added, value } = node()
  added.onExecuted({ aspect_ratio: ['16:9'] })
  assert.deepEqual([value('x'), value('y'), value('aspect_ratio')], [16, 9, '16:9'])
})

// ComfyUI reports null for a node it had no need to run again
test('leaves the numbers alone after a run that picked nothing', () => {
  const { node: added, change, value } = node()
  change('x', 7)
  added.onExecuted(null)
  added.onExecuted({})
  assert.deepEqual([value('x'), value('y'), value('aspect_ratio')], [7, 1, 'custom'])
})

test('leaves other nodes alone', () => {
  const other = { comfyClass: 'SuaveplanPrompt', widgets: [] }
  extension.nodeCreated(other)
  assert.deepEqual(other.widgets, [])
})
