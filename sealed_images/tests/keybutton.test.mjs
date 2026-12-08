import assert from 'node:assert/strict'
import { registerHooks } from 'node:module'
import { test } from 'node:test'

// stand-ins for the two ComfyUI modules the page code imports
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

// whether the server says the key is open
let unlocked = false
const extensions = []
globalThis.api = {
  addEventListener() {},
  fetchApi: async () => Response.json({ keys: true, unlocked })
}
globalThis.app = {
  rootGraph: { nodes: [], subgraphs: new Map() },
  registerExtension: (extension) => extensions.push(extension)
}
// the key button is coloured, and the gallery button shown, by a class on the root of the page
const classes = new Set()
const styles = []
globalThis.document = {
  addEventListener() {},
  head: { insertAdjacentHTML: (where, html) => styles.push(html) },
  documentElement: { classList: { toggle: (name, force) => (force ? classes.add(name) : classes.delete(name)) } }
}
globalThis.setInterval = () => 0

const { refreshButtons } = await import('../../web/keys.js')
await import('../../web/popup.js')
await import('../../web/gallery.js')
const popup = extensions.find((extension) => extension.name === 'suaveplan.popup')
await popup.setup()
const gallery = extensions.find((extension) => extension.name === 'suaveplan.gallery')
gallery.setup()

const green = () => classes.has('suaveplan-unlocked')

test('the key button is red while the key is locked', () => {
  assert.equal(green(), false)
})

test('it turns green when the key is unlocked, and red again when it locks', async () => {
  unlocked = true
  await refreshButtons()
  assert.equal(green(), true)
  unlocked = false
  await refreshButtons()
  assert.equal(green(), false)
})

test('a page opened while the key is unlocked shows it green at once', async () => {
  unlocked = true
  await popup.setup()
  assert.equal(green(), true)
})

test('the gallery button is left out of the top bar while the key is locked', () => {
  const [{ class: name }] = gallery.actionBarButtons
  assert.ok(styles.some((style) => style.includes(`html:not(.suaveplan-unlocked) .${name} { display: none }`)))
})
