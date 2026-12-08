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

let answer
let laid
// whether the node's own picture was off when one was laid over it
let ownOff
globalThis.api = {
  fetchApi: async () => answer,
  dispatchCustomEvent: (type, { blob, displayNodeId }) => {
    ownOff = globalThis.app.rootGraph.nodes[0].hideOutputImages
    globalThis.app.nodePreviewImages[displayNodeId] = ['blob:preview']
    laid.push(blob)
  }
}
let extension
globalThis.app = {
  rootGraph: { nodes: [] },
  nodePreviewImages: {},
  registerExtension: (added) => { extension = added }
}

const { showPictures } = await import('../../web/picture.js')

const picture = (sealed) => new Response('picture', { headers: { 'Suaveplan-Sealed': sealed ? '1' : '0' } })
const refusal = () => new Response('{}', { status: 400 })
const settle = () => new Promise((resolve) => setTimeout(resolve, 50))

// a loader in the workflow; show() gives what is laid over its box when the server answers that
function loader() {
  const node = { id: 1, comfyClass: 'SuaveplanLoadImage', isSubgraphNode: () => false, graph: { isRootGraph: true },
    widgets: [{ name: 'image', value: 'a.png' }] }
  globalThis.app.rootGraph.nodes = [node]
  globalThis.app.nodePreviewImages = {}
  return async function show(response) {
    answer = response
    laid = []
    showPictures()
    await settle()
    return laid
  }
}

test('lays the picture over a loader of an encrypted file', async () => {
  const [blob] = await loader()(picture(true))
  assert.equal(await blob.text(), 'picture')
})

test('empties the box when the next file cannot be shown', async () => {
  const show = loader()
  await show(picture(true))
  const [blob] = await show(refusal())
  assert.equal(blob.type, 'image/png')
  assert.equal(Buffer.from(await blob.arrayBuffer()).readUInt32BE(16), 1)
})

// Nodes 2.0 draws a live preview in a panel of its own, under the node's picture, which would then show it as well
test('turns off the picture of the node itself, so that it is not shown twice', async () => {
  await loader()(picture(true))
  assert.equal(ownOff, true)
})

// a run takes the preview away, and with the node's own picture off the box would be left empty
test('lays the picture again once ComfyUI has taken it away', async (t) => {
  t.mock.timers.enable({ apis: ['setInterval'] })
  extension.setup()
  await loader()(picture(true))
  const look = async () => {
    answer = picture(true)
    laid = []
    t.mock.timers.tick(500)
    await settle()
    return laid.length
  }
  assert.equal(await look(), 0)
  delete globalThis.app.nodePreviewImages[1]
  assert.equal(await look(), 1)
})

test('leaves a loader of ordinary pictures to ComfyUI', async () => {
  const show = loader()
  assert.deepEqual(await show(picture(false)), [])
  assert.deepEqual(await show(refusal()), [])
  assert.equal(globalThis.app.rootGraph.nodes[0].hideOutputImages, undefined)
})
