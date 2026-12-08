import assert from 'node:assert/strict'
import { test } from 'node:test'

import { baseName, connectedNames, uniqueNames } from '../../web/naming.js'

test('a renamed label wins', () =>
  assert.equal(baseName({ label: 'l', name: 'locale', type: 'SUAVEPLAN_PIPE' }, 'x'), 'l'))
test('a real output name is used', () =>
  assert.equal(baseName({ name: 'locale', type: 'SUAVEPLAN_PIPE' }, 'x'), 'locale'))
test('a type-only name gives the title', () =>
  assert.equal(baseName({ name: 'STRING', type: 'STRING' }, 'style'), 'style'))
test('dots and braces become underscores', () =>
  assert.equal(baseName({ label: 'my.style{1}', name: 'a', type: 'STRING' }, 't'), 'my_style_1_'))
test('blank never gives an empty name', () =>
  assert.equal(baseName({ label: '  ', name: 'STRING', type: 'STRING' }, ' '), 'value'))
test('clashes are numbered', () =>
  assert.deepEqual(uniqueNames(['locale', 'locale', 'locale']), ['locale', 'locale2', 'locale3']))
test('a number never takes a real name', () =>
  assert.deepEqual(uniqueNames(['locale', 'locale', 'locale2']), ['locale', 'locale3', 'locale2']))
test('a name ending in a number counts on from it', () =>
  assert.deepEqual(uniqueNames(['pipe1', 'pipe1', 'pipe1', 'pipe3']), ['pipe1', 'pipe2', 'pipe4', 'pipe3']))
test('leading zeros are kept', () =>
  assert.deepEqual(uniqueNames(['image_01', 'image_01']), ['image_01', 'image_02']))

// stand-ins for the few LiteGraph calls connectedNames makes
function graphOf(nodes, subgraphInputs = []) {
  const graph = { inputs: subgraphInputs, getNodeById: (id) => nodes.find((n) => n.id === id) }
  for (const node of nodes) {
    node.graph = graph
    node.inputs ??= []
    node.isInputConnected = (i) => !!node.links?.[i]
    node.getInputLink = (i) => node.links?.[i] ?? null
  }
  return graph
}
const locale = { id: '1', type: 'SuaveplanLocale', title: 'Suaveplan Locale',
  outputs: [{ name: 'pipe', type: 'SUAVEPLAN_PIPE' }] }
const text = { id: '2', type: 'PrimitiveString', title: 'style', outputs: [{ name: 'STRING', type: 'STRING' }] }
const link = (origin_id, origin_slot = 0) => ({ origin_id, origin_slot })

test('connected inputs are named in socket order', () => {
  const prompt = { id: '3', type: 'SuaveplanPrompt',
    inputs: [{ name: 'inputs.value0' }, { name: 'inputs.value1' }, { name: 'inputs.value2' },
      { name: 'inputs.value3' }, { name: 'prompt' }],
    links: [link('1'), link('2'), link('1'), null, link('2')] }
  graphOf([locale, text, prompt])
  assert.deepEqual(connectedNames(prompt), { value0: 'pipe', value1: 'style', value2: 'pipe2' })
})

test('a reroute is looked through to the real source', () => {
  const reroute = { id: '4', type: 'Reroute', title: 'Reroute', outputs: [{ name: '', type: '*' }], links: [link('1')] }
  const prompt = { id: '3', type: 'SuaveplanPrompt', inputs: [{ name: 'inputs.value0' }], links: [link('4')] }
  graphOf([locale, reroute, prompt])
  assert.deepEqual(connectedNames(prompt), { value0: 'pipe' })
})

test('an input wired from outside a subgraph takes the subgraph input name', () => {
  const prompt = { id: '3', type: 'SuaveplanPrompt', inputs: [{ name: 'inputs.value0' }], links: [link('-10', 1)] }
  graphOf([prompt], [{ name: 'a', type: '*' }, { name: 'value0', label: 'outside', type: '*' }])
  assert.deepEqual(connectedNames(prompt), { value0: 'outside' })
})
