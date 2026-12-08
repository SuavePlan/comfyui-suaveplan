import { api } from '../../scripts/api.js'
import { app } from '../../scripts/app.js'
import { ComfyWidgets } from '../../scripts/widgets.js'
import { connectedNames } from './naming.js'

const DEBUG_NODE = 'SuaveplanDebug'
// the nodes whose growing inputs become {{variables}}
const VARIABLE_NODES = ['SuaveplanPrompt', 'SuaveplanSaveImage', DEBUG_NODE]
const LORA_APPLY = 'SuaveplanLoraApply'
// every node whose growing inputs are named after what is connected to them
const GROWING_NODES = [...VARIABLE_NODES, LORA_APPLY, 'SuaveplanConcatenate']
const OWN_NODES = ['SuaveplanPrompt', 'SuaveplanLocale', 'SuaveplanAspectRatio', 'SuaveplanLoraStack']
const EMPTY_SOCKET = '+'

// what the growing inputs of a node are called, up to the number
const growingPrefix = (node) => (node.comfyClass === LORA_APPLY ? 'stacks.' : 'inputs.')

function labelInputs(node) {
  const prefix = growingPrefix(node)
  const names = connectedNames(node, prefix)
  for (const input of node.inputs) {
    if (!input.name.startsWith(prefix)) continue
    const label = names[input.name.slice(prefix.length)] ?? EMPTY_SOCKET
    if (input.label === label) continue
    input.label = label
    node.setDirtyCanvas(true, true)
  }
}

let refreshScheduled = false
// waits a frame, so ComfyUI has finished moving links between the growing inputs
function scheduleRefresh() {
  if (refreshScheduled) return
  refreshScheduled = true
  requestAnimationFrame(() => {
    refreshScheduled = false
    for (const graph of [app.rootGraph, ...app.rootGraph.subgraphs.values()]) {
      // a retitle is only announced here; adding the same listener again does nothing
      graph.events.addEventListener('node:property:changed', scheduleRefresh)
      graph.nodes.filter((node) => GROWING_NODES.includes(node.comfyClass)).forEach(labelInputs)
    }
  })
}

// A copy made without some of its links keeps their empty sockets. ComfyUI's growing inputs close up after a
// disconnect, so one is reported for each empty socket ahead of the last. A node without spares is left alone,
// since closing up also resets the node's height.
function dropSpareSockets(node) {
  if (!node.graph) return
  const prefix = growingPrefix(node)
  const grown = node.inputs.flatMap((input, slot) => (input.name.startsWith(prefix) ? [slot] : []))
  for (const slot of grown.slice(0, -1).reverse()) {
    if (!node.isInputConnected(slot)) node.onConnectionsChange(LiteGraph.INPUT, slot, false, null, node.inputs[slot])
  }
}

// ComfyUI's configure puts the sockets a new node already has ahead of the rest, which moves the grown ones behind
// the text fields: pasted links then land on the wrong sockets and a reload adds a spare one. With every saved grown
// socket already in its place, there is nothing for it to move.
function keepSocketOrder(node) {
  const prefix = growingPrefix(node)
  const configure = node.configure
  node.configure = function (data) {
    data.inputs?.forEach((saved, slot) => {
      if (!saved.name.startsWith(prefix) || this.inputs.some((input) => input.name === saved.name)) return
      this.addInput(saved.name, saved.type, { shape: saved.shape, localized_name: saved.localized_name })
      this.inputs.splice(slot, 0, this.inputs.pop())
    })
    configure.call(this, data)
    // a copy's links are made after this, all before the next frame
    requestAnimationFrame(() => dropSpareSockets(this))
  }
}

function feedsVariables(node, slot) {
  return (node.getOutputNodes(slot) ?? []).some(
    (target) => VARIABLE_NODES.includes(target.comfyClass) || (target.type === 'Reroute' && feedsVariables(target, 0))
  )
}

// a read-only box on the debug node for what the last run found
function addReport(node) {
  const report = ComfyWidgets.STRING(node, 'report', ['STRING', { multiline: true }], app).widget
  report.inputEl.readOnly = true
  report.options.read_only = true
  // neither saved with the workflow nor sent with the prompt
  report.serialize = false
  report.options.serialize = false

  const onExecuted = node.onExecuted
  node.onExecuted = function (output) {
    onExecuted?.apply(this, arguments)
    report.value = output.text.join('\n')
  }
}

async function renameOutput(node, output) {
  const name = await app.extensionManager.dialog.prompt({
    title: 'Rename output',
    message: 'Variable name (blank restores the default)',
    defaultValue: output.label || output.name
  })
  if (name === null) return
  node.graph.beforeChange()
  output.label = name.trim() || undefined
  node.graph.afterChange()
  node.setDirtyCanvas(true, true)
}

app.registerExtension({
  name: 'suaveplan.nodes',

  setup() {
    // renaming a slot has no event of its own
    api.addEventListener('graphChanged', scheduleRefresh)
    // classic "Rename Slot" calls this at once, but graphChanged only follows with the next click
    const onAfterChange = app.canvas.onAfterChange
    app.canvas.onAfterChange = function (...args) {
      onAfterChange?.apply(this, args)
      scheduleRefresh()
    }
  },

  afterConfigureGraph: scheduleRefresh,

  nodeCreated(node) {
    if (!GROWING_NODES.includes(node.comfyClass)) return
    if (node.comfyClass === DEBUG_NODE) addReport(node)

    // Lora Apply only names its sockets; it has no variables to send
    if (VARIABLE_NODES.includes(node.comfyClass)) {
      const names = node.widgets.find((widget) => widget.name === 'names')
      names.hidden = true
      names.options.hidden = true
      names.serializeValue = () => JSON.stringify(connectedNames(node))
    }

    const onConnectionsChange = node.onConnectionsChange
    node.onConnectionsChange = function (...args) {
      onConnectionsChange?.apply(this, args)
      scheduleRefresh()
    }
    // ComfyUI's growing inputs close up a frame after a disconnect, which throws if the node was deleted meanwhile.
    // They first ask whether the slot has a link again and stop if it does, so a deleted node says yes.
    const getInputLink = node.getInputLink
    node.getInputLink = function (slot) {
      return this.graph ? getInputLink.call(this, slot) : true
    }

    keepSocketOrder(node)
    scheduleRefresh()
  },

  getNodeMenuItems(node) {
    const own = OWN_NODES.includes(node.comfyClass)
    return (node.outputs ?? []).flatMap((output, slot) => {
      // an image is never a variable, even when it feeds the encrypted saver
      if (!own && (output.type === 'IMAGE' || !feedsVariables(node, slot))) return []
      return [{ content: `Rename output: ${output.label || output.name}`, callback: () => renameOutput(node, output) }]
    })
  }
})
