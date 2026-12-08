import { api } from '../../scripts/api.js'
import { app } from '../../scripts/app.js'

// SuavePlan Lora Stack's rows: a lora and a strength each, with an empty row always left at the bottom, and a filter
// that narrows the lists. The rows and the filter are only in the page: what is saved and run is the list in `loras`.

const NONE = 'none'

let files = []
// what updates each stack on the page when the files change
const refreshers = new Set()

async function loadFiles() {
  files = await (await api.fetchApi('/models/loras')).json()
  refreshers.forEach((refresh) => refresh())
}

function pageOnly(widget) {
  widget.serialize = false
  return widget
}

app.registerExtension({
  name: 'suaveplan.lora',

  setup: loadFiles,
  // ComfyUI's refresh (r) updates the lists of its own nodes
  refreshComboInNodes: loadFiles,

  nodeCreated(node) {
    if (node.comfyClass !== 'SuaveplanLoraStack') return
    const loras = node.widgets.find((widget) => widget.name === 'loras')
    loras.hidden = true
    loras.options.hidden = true
    const filter = pageOnly(node.addWidget('text', 'filter', '', () => refresh(), { serialize: false }))
    const regex = pageOnly(node.addWidget('toggle', 'enable_regex', false, () => refresh(), { serialize: false }))
    // above the rows
    node.widgets.unshift(...node.widgets.splice(-2))

    // { lora, strength } widgets; the last one is always the empty row
    const rows = []
    const entry = ({ lora, strength }) => [lora.value, strength.value]

    // which files the filter lets through: those with every word of it, or with enable_regex those the whole of it matches
    const matcher = () => {
      let pattern
      let invalid = false
      if (regex.value) {
        try {
          pattern = new RegExp(filter.value, 'i')
        } catch {
          invalid = true
        }
      }
      const label = invalid ? 'filter (invalid regex)' : 'filter'
      if (filter.label !== label) {
        filter.label = label
        node.setDirtyCanvas(true, true)
      }
      // a half-typed pattern is not worth an empty list
      if (invalid) return () => true
      if (pattern) return (file) => pattern.test(file.replaceAll('\\', '/'))
      const words = filter.value.toLowerCase().replaceAll('\\', '/').split(/\s+/)
      return (file) => {
        const path = file.toLowerCase().replaceAll('\\', '/')
        return words.every((word) => path.includes(word))
      }
    }
    const refresh = () => {
      const matches = matcher()
      for (const { lora } of rows) {
        lora.options.values = [NONE, ...files.filter((file) => file === lora.value || matches(file))]
      }
    }
    const save = () => {
      loras.value = JSON.stringify(
        rows.filter(({ lora }) => lora.value !== NONE).map(({ lora, strength }) => ({ lora: lora.value, strength: strength.value }))
      )
    }
    const resize = () => {
      node.setSize([node.size[0], node.computeSize()[1]])
      node.setDirtyCanvas(true, true)
    }

    const addRow = ([name, value]) => {
      const number = rows.length + 1
      const row = {
        lora: pageOnly(node.addWidget('combo', `lora${number}`, name, () => picked(row), { values: [NONE], serialize: false })),
        strength: pageOnly(
          node.addWidget('number', `strength${number}`, value, save, {
            min: -10, max: 10, step: 0.1, step2: 0.01, precision: 2, round: 0.01, serialize: false
          })
        )
      }
      rows.push(row)
    }
    // the numbering starts again, so that it never has a gap
    const rebuild = (entries) => {
      for (const { lora, strength } of rows.splice(0)) {
        node.removeWidget(lora)
        node.removeWidget(strength)
      }
      entries.forEach(addRow)
      refresh()
    }

    const picked = (row) => {
      const last = row === rows.at(-1)
      if (row.lora.value === NONE && !last) {
        rebuild(rows.filter((other) => other !== row).map(entry))
        resize()
      } else if (row.lora.value !== NONE && last) {
        addRow([NONE, 1])
        refresh()
        resize()
      }
      save()
    }

    // a workflow puts its list in without telling the widgets, then configures the node
    const onConfigure = node.onConfigure
    node.onConfigure = function (...args) {
      onConfigure?.apply(this, args)
      rebuild([...JSON.parse(loras.value).map(({ lora, strength }) => [lora, strength]), [NONE, 1]])
    }
    const onRemoved = node.onRemoved
    node.onRemoved = function (...args) {
      onRemoved?.apply(this, args)
      refreshers.delete(refresh)
    }

    refreshers.add(refresh)
    rebuild([[NONE, 1]])
  }
})
