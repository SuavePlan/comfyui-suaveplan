import assert from 'node:assert/strict'
import { registerHooks } from 'node:module'
import { test } from 'node:test'

// stand-ins for the ComfyUI modules and globals the page code uses
const STUBS = {
  '../../scripts/api.js': 'export const api = globalThis.api',
  '../../scripts/app.js': 'export const app = globalThis.app',
  '../../scripts/widgets.js': 'export const ComfyWidgets = {}'
}
registerHooks({
  resolve: (specifier, context, next) =>
    specifier in STUBS
      ? { url: `data:text/javascript,${encodeURIComponent(STUBS[specifier])}`, shortCircuit: true }
      : next(specifier, context)
})

let extension
globalThis.api = {}
globalThis.app = {
  rootGraph: { nodes: [], subgraphs: new Map(), events: { addEventListener() {} } },
  registerExtension: (added) => { extension = added }
}
globalThis.LiteGraph = { INPUT: 1 }
const frames = []
globalThis.requestAnimationFrame = (frame) => frames.push(frame)
const nextFrame = () => frames.splice(0).forEach((frame) => frame())

await import('../../web/suaveplan.js')

// a new node of the given class with its sockets; reported holds what its growing inputs are told
function create(comfyClass, inputs, widgets = []) {
  const node = {
    comfyClass,
    graph: {},
    inputs,
    widgets,
    reported: [],
    addInput(name) { this.inputs.push({ name }) },
    // sources holds the link behind each connected slot
    getInputLink(slot) { return this.sources?.[slot] ?? null },
    isInputConnected(slot) { return this.inputs[slot].link != null },
    onConnectionsChange(type, slot, connected) { this.reported.push([type, slot, connected]) },
    setDirtyCanvas() {},
    // as in ComfyUI, the saved links come back by socket; configured keeps the order it found them in
    configure(data) {
      this.configured = this.inputs.map((input) => input.name)
      for (const input of this.inputs) input.link = data.inputs.find((saved) => saved.name === input.name)?.link
    }
  }
  extension.nodeCreated(node)
  return node
}

// a new SuavePlan Prompt: one empty grown socket and a text field
const prompt = () => create('SuaveplanPrompt', [{ name: 'inputs.value0' }, { name: 'prompt' }], [{ name: 'names', options: {} }])

// a new SuavePlan Lora Apply: one empty grown socket among its fields, and no names to keep
const apply = () => create('SuaveplanLoraApply',
  [{ name: 'model' }, { name: 'stacks.lora_stack0' }, { name: 'lora_stack_enabled' }, { name: 'seed' }])

// saved sockets, grown ones first, linked where there is a 1
const saved = (...links) => ({
  inputs: [...links.map((linked, i) => ({ name: `inputs.value${i}`, link: linked ? i + 1 : null })), { name: 'prompt' }]
})

// the same for a Lora Apply: the model first, the fields after the grown sockets
const savedApply = (...links) => ({
  inputs: [{ name: 'model' },
    ...links.map((linked, i) => ({ name: `stacks.lora_stack${i}`, link: linked ? i + 1 : null })),
    { name: 'lora_stack_enabled' }, { name: 'seed' }]
})

// ComfyUI's growing inputs close up a frame after a disconnect, and stop if the slot has a link again
test('a deleted node says its socket has a link, so ComfyUI does not close it up', () => {
  const node = prompt()
  assert.equal(node.getInputLink(0), null)
  node.graph = null
  assert.equal(node.getInputLink(0), true)
})

test('puts the saved grown sockets in their places before ComfyUI configures a node', () => {
  const node = prompt()
  node.configure(saved(1, 1, 0))
  assert.deepEqual(node.configured, ['inputs.value0', 'inputs.value1', 'inputs.value2', 'prompt'])
})

test('closes up the empty sockets a partial copy leaves, from the last one back', () => {
  const node = prompt()
  node.configure(saved(0, 0, 1, 0))
  nextFrame()
  assert.deepEqual(node.reported, [[1, 1, false], [1, 0, false]])
})

test('leaves a node with no spare socket as it is', () => {
  const node = prompt()
  node.configure(saved(1, 1, 0))
  nextFrame()
  assert.deepEqual(node.reported, [])
})

test('leaves a copy that was deleted at once as it is', () => {
  const node = prompt()
  node.configure(saved(0, 1, 0))
  node.graph = null
  nextFrame()
  assert.deepEqual(node.reported, [])
})

const APPLY_ORDER = (count) => ['model', ...Array.from({ length: count }, (_, i) => `stacks.lora_stack${i}`),
  'lora_stack_enabled', 'seed']

test('a lora apply keeps its saved stack sockets between the model and its fields', () => {
  const node = apply()
  node.configure(savedApply(1, 1, 0))
  assert.deepEqual(node.configured, APPLY_ORDER(3))
})

test('a lora apply closes up the empty sockets a partial copy leaves', () => {
  const node = apply()
  node.configure(savedApply(0, 1, 0))
  nextFrame()
  assert.deepEqual(node.reported, [[1, 1, false]])
})

// a Lora Stack node as the source of a link
const stackSource = { type: 'SuaveplanLoraStack', title: 'SuavePlan Lora Stack',
  outputs: [{ name: 'lora_stack', type: 'SUAVEPLAN_LORA_STACK' }] }

test('a lora apply shows + on its empty socket and a name on each connected one', () => {
  const node = apply()
  node.configure(savedApply(1, 1, 0))
  node.graph = { getNodeById: () => stackSource }
  node.sources = { 1: { origin_id: '7', origin_slot: 0 }, 2: { origin_id: '8', origin_slot: 0 } }
  app.rootGraph.nodes.push(node)
  nextFrame()
  app.rootGraph.nodes.length = 0
  assert.deepEqual(node.inputs.map((input) => input.label),
    [undefined, 'lora_stack', 'lora_stack2', '+', undefined, undefined])
})

test('a lora apply needs no names field', () => {
  assert.doesNotThrow(apply)
})

test('a lora stack output can always be renamed, to name its socket on a lora apply', () => {
  const stack = { comfyClass: 'SuaveplanLoraStack', outputs: [stackSource.outputs[0]], getOutputNodes: () => [] }
  assert.deepEqual(extension.getNodeMenuItems(stack).map((item) => item.content), ['Rename output: lora_stack'])
})

// a new SuavePlan Concatenate: one empty grown socket and the separator, and no names to keep
const concatenate = () => create('SuaveplanConcatenate', [{ name: 'inputs.string0' }, { name: 'separator' }])

test('a concatenate keeps its saved string sockets ahead of the separator', () => {
  const node = concatenate()
  node.configure({ inputs: [{ name: 'inputs.string0', link: 1 }, { name: 'inputs.string1', link: 2 },
    { name: 'inputs.string2', link: null }, { name: 'separator' }] })
  assert.deepEqual(node.configured, ['inputs.string0', 'inputs.string1', 'inputs.string2', 'separator'])
})

test('a concatenate shows + on its empty socket and the source name on each connected one', () => {
  const node = concatenate()
  node.configure({ inputs: [{ name: 'inputs.string0', link: 1 }, { name: 'inputs.string1', link: null }, { name: 'separator' }] })
  node.graph = { getNodeById: () => ({ type: 'SuaveplanRandomLine', title: 'SuavePlan Random Line',
    outputs: [{ name: 'line', type: 'STRING' }] }) }
  node.sources = { 0: { origin_id: '7', origin_slot: 0 } }
  app.rootGraph.nodes.push(node)
  nextFrame()
  app.rootGraph.nodes.length = 0
  assert.deepEqual(node.inputs.map((input) => input.label), ['line', '+', undefined])
})
