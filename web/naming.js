// How a connected input gets its {{variable}} name. Kept free of side effects: ComfyUI imports every file in web/.

// a link whose origin is this id comes from outside the subgraph
const SUBGRAPH_INPUT_ID = '-10'

export function baseName(slot, title) {
  // an output still called by its type ("STRING") says nothing, so the node's title is used
  const name = slot.label?.trim() || (slot.name !== String(slot.type) && slot.name) || title
  return String(name || '').replace(/[.{}]/g, '_').trim() || 'value'
}

export function uniqueNames(bases) {
  const real = new Set(bases)
  const used = new Set()
  return bases.map((base) => {
    // a name already ending in a number counts on from it: pipe1, pipe2
    const [, stem, number] = base.match(/^(.*?)(\d*)$/)
    let name = base
    for (let i = number ? Number(number) + 1 : 2; used.has(name) || (name !== base && real.has(name)); i++) {
      name = stem + String(i).padStart(number.length, '0')
    }
    used.add(name)
    return name
  })
}

function sourceName(graph, link) {
  while (link) {
    if (String(link.origin_id) === SUBGRAPH_INPUT_ID) {
      const slot = graph.inputs[link.origin_slot]
      return baseName(slot, slot.name)
    }
    const node = graph.getNodeById(link.origin_id)
    if (node.type !== 'Reroute') return baseName(node.outputs[link.origin_slot], node.title)
    link = node.getInputLink(0)
  }
  return baseName({}, '')
}

// {"value0": variable name} for every connected growing input of a node, the ones whose names start with prefix
export function connectedNames(node, prefix = 'inputs.') {
  const slots = []
  const bases = []
  node.inputs.forEach((input, index) => {
    if (!input.name.startsWith(prefix) || !node.isInputConnected(index)) return
    slots.push(input.name.slice(prefix.length))
    bases.push(sourceName(node.graph, node.getInputLink(index)))
  })
  return Object.fromEntries(uniqueNames(bases).map((name, i) => [slots[i], name]))
}
