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

// what ComfyUI's own file handling is given, and what is sent to the server
let handled
let sent
// whether the server says the key is open
let unlocked = false
const extensions = []
// the nodes ComfyUI's store was told to take the picture of
let revoked = []
globalThis.api = {
  addEventListener() {},
  fetchApi: async (url) => {
    sent.push(url)
    return Response.json(url === '/suaveplan/key' ? { unlocked } : { workflow: '{"id": 7}' })
  }
}
globalThis.app = {
  rootGraph: { nodes: [], subgraphs: new Map() },
  extensionManager: { _p: { _s: new Map([['nodeOutput', { revokePreviewsByExecutionId: (id) => revoked.push(id) }]]) } },
  handleFile: async (file) => handled.push(file),
  registerExtension: (extension) => extensions.push(extension)
}
globalThis.document = { addEventListener() {} }
globalThis.setInterval = () => 0

// the browser's decoding: a file here carries what would be found in its first pixels, and one without them is broken
let opened
globalThis.createImageBitmap = async (file) => {
  opened++
  if (file.pixels === undefined) throw new Error('cannot be decoded')
  return file
}
globalThis.OffscreenCanvas = class {
  getContext() {
    let pixels
    return {
      drawImage: (picture) => { pixels = picture.pixels },
      // red, green and blue from the picture, and a fourth byte for transparency
      getImageData: (x, y, width) => ({
        data: Uint8ClampedArray.from({ length: width * 4 }, (_, i) => i % 4 === 3 ? 255 : pixels.charCodeAt(i - (i >> 2)))
      })
    }
  }
}

const { refreshButtons, watchLock } = await import('../../web/keys.js')
extensions.find((extension) => extension.name === 'suaveplan.keys').setup()

// the start of a PNG of the given size, in a file of the given length
function png({ width = 4, height = width, length = 100, pixels, marker = '' } = {}) {
  const bytes = new Uint8Array(length)
  const view = new DataView(bytes.buffer)
  view.setUint32(0, 0x89504e47)
  view.setUint32(16, width)
  view.setUint32(20, height)
  bytes.set(new TextEncoder().encode(marker), 37)
  return Object.assign(new File([bytes], 'image.png', { type: 'image/png' }), { pixels })
}

// drops a file on the canvas; gives what ComfyUI is left to handle
async function drop(file) {
  handled = []
  sent = []
  opened = 0
  await globalThis.app.handleFile(file)
  return handled
}

test('restores the workflow of an encrypted file by its marker, without opening the picture', async () => {
  const [workflow] = await drop(png({ marker: 'spSl' }))
  assert.equal(await workflow.text(), '{"id": 7}')
  assert.equal(opened, 0)
})

test('restores the workflow of a copy that lost the marker, in either format', async () => {
  for (const pixels of ['SPSEAL1:\0', 'SPSEAL2:\0']) {
    const [workflow] = await drop(png({ pixels }))
    assert.equal(workflow.name, 'image.json', pixels)
    assert.equal(await workflow.text(), '{"id": 7}', pixels)
  }
})

test('leaves other pictures to ComfyUI', async () => {
  const ordinary = png({ pixels: 'ordinary.' })
  assert.equal((await drop(ordinary))[0], ordinary)
  assert.deepEqual(sent, [])
})

// noise is square and does not compress, which spares opening nearly every other file
test('does not open a file that is not a square PNG, or is small enough to be compressed', async () => {
  const pixels = 'SPSEAL1:\0'
  const others = [
    png({ width: 4, height: 5, pixels }),
    png({ width: 100, length: 100 * 100 * 3 - 1, pixels }),
    new File(['{}'], 'workflow.json'),
    new File(['a text file long enough to have the bytes of a size'], 'notes.txt')
  ]
  for (const file of others) {
    assert.equal((await drop(file))[0], file, file.name)
    assert.equal(opened, 0, file.name)
  }
})

// ComfyUI may still find a workflow in a picture the browser cannot open
test('leaves a picture that cannot be opened to ComfyUI', async () => {
  const broken = png()
  assert.equal((await drop(broken))[0], broken)
})

// the key button has its own first look, so a lock made before the first look here must be told too
test('tells whoever watches the lock what it first finds, and then each change, with the state', async () => {
  sent = []
  const seen = []
  watchLock((state) => seen.push(state.unlocked))

  for (unlocked of [false, false, true, true, false, false]) await refreshButtons()

  assert.deepEqual(seen, [false, true, false])
})

// ComfyUI keeps the last picture of a node until the node runs again, so turning the preview off takes it away.
// The node ComfyUI makes for Save Image has the switch, and this code adds its key button.
function saveNode(id) {
  const node = { id, comfyClass: 'SuaveplanSaveImage', isSubgraphNode: () => false, graph: { isRootGraph: true },
    widgets: [{ name: 'preview', value: true }], setDirtyCanvas() {} }
  node.addWidget = (type, name) => node.widgets[node.widgets.push({ name }) - 1]
  extensions.find((extension) => extension.name === 'suaveplan.keys').nodeCreated(node)
  globalThis.app.rootGraph.nodes = [node]
  return node
}

const switchPreview = (node, on) => {
  revoked = []
  node.widgets.find((widget) => widget.name === 'preview').callback(on)
  return revoked
}

test('takes the picture off a Save Image node when its preview is turned off', () => {
  assert.deepEqual(switchPreview(saveNode(5), false), ['5'])
})

test('leaves the picture of a Save Image node when its preview is turned on', () => {
  assert.deepEqual(switchPreview(saveNode(5), true), [])
})

test('finds a Save Image node inside a subgraph by the id ComfyUI runs it by', () => {
  const node = saveNode(5)
  globalThis.app.rootGraph.nodes = [{ id: 7, isSubgraphNode: () => true, subgraph: { nodes: [node] } }]
  assert.deepEqual(switchPreview(node, false), ['7:5'])
})
