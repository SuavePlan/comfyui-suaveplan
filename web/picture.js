import { api } from '../../scripts/api.js'
import { app } from '../../scripts/app.js'

// SuavePlan Load Image's picture box. ComfyUI draws the file itself there, which for an encrypted picture is noise.
// The decrypted picture is laid over it as a live preview, which is only ever held in this page's memory.

const LOAD_NODE = 'SuaveplanLoadImage'
// one see-through pixel, to empty a box with: a picture that fails to load leaves the last one drawn
const EMPTY = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNgYGBgAAAABQABeqhXUAAAAABJRU5ErkJggg=='

// every node of a class in the workflow, inside subgraphs too, with the id ComfyUI runs it by
function nodesOf(comfyClass, graph = app.rootGraph, path = '') {
  return graph.nodes.flatMap((node) => {
    if (node.isSubgraphNode()) return nodesOf(comfyClass, node.subgraph, `${path}${node.id}:`)
    return node.comfyClass === comfyClass ? [{ node, id: `${path}${node.id}` }] : []
  })
}

const loaders = () => nodesOf(LOAD_NODE)

async function showPicture({ node, id }) {
  const widget = node.widgets.find((widget) => widget.name === 'image')
  const image = widget.value
  // nothing to show while the input folder is empty
  if (!image) return
  const response = await api.fetchApi('/suaveplan/picture', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ image })
  })
  // for a file that is gone or is no picture the box is emptied, not left with what may be a decrypted one
  const blob = await (response.ok ? response : await fetch(EMPTY)).blob()
  // another file may have been picked meanwhile
  if (widget.value !== image) return
  // ComfyUI's own drawing is left alone until the node has held an encrypted picture
  node.suaveplanSealed ||= response.headers.get('Suaveplan-Sealed') === '1'
  if (!node.suaveplanSealed) return
  // Nodes 2.0 draws a live preview under the node's own picture, which shows it as well: that one is turned off
  node.hideOutputImages = true
  api.dispatchCustomEvent('b_preview_with_metadata', { blob, displayNodeId: id })
}

// ComfyUI keeps a node's last picture until the node runs again, and only its store of node pictures can take it away
export function removePicture(node) {
  const { id } = nodesOf(node.comfyClass).find((found) => found.node === node)
  app.extensionManager._p._s.get('nodeOutput').revokePreviewsByExecutionId(id)
}

// brings the boxes up to date with their files and the lock, or just the one node's
export function showPictures(only) {
  loaders().filter(({ node }) => !only || node === only).forEach(showPicture)
}

// whether a node has had a picture laid over it that ComfyUI has since taken away
function isBare({ node }) {
  // ComfyUI files a node's preview under its id, with its subgraph's in front inside one
  const id = node.graph.isRootGraph ? node.id : `${node.graph.id}:${node.id}`
  return node.suaveplanSealed && !app.nodePreviewImages[id]
}

app.registerExtension({
  name: 'suaveplan.picture',

  setup() {
    // a run takes the preview away, and with the node's own picture turned off the box would be left empty
    setInterval(() => loaders().filter(isBare).forEach(showPicture), 500)
  },

  nodeCreated(node) {
    if (node.comfyClass !== LOAD_NODE) return
    const widget = node.widgets.find((widget) => widget.name === 'image')
    const callback = widget.callback
    widget.callback = function (...args) {
      callback?.apply(this, args)
      showPictures(node)
    }
    // a workflow gives the node its file, and the node its place in the graph, after this
    requestAnimationFrame(() => showPictures(node))
  }
})
