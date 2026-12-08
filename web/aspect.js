import { app } from '../../scripts/app.js'

// SuavePlan Any Aspect Ratio's list of standard ratios, which fills in x and y. It is only in the page: x and y are
// what is saved and run. With a picture connected, a run picks the ratio instead, and it is filled in here.

// aspect_node.py has the same list
const RATIOS = ['1:1', '3:2', '2:3', '4:3', '3:4', '5:4', '4:5', '16:9', '9:16', '21:9', '9:21']
const CUSTOM = 'custom'

app.registerExtension({
  name: 'suaveplan.aspect',

  nodeCreated(node) {
    if (node.comfyClass !== 'SuaveplanAspectRatio') return
    const [x, y] = ['x', 'y'].map((name) => node.widgets.find((widget) => widget.name === name))
    const fill = (ratio) => { [x.value, y.value] = ratio.split(':').map(Number) }
    const list = node.addWidget('combo', 'aspect_ratio', CUSTOM, (ratio) => {
      if (ratio !== CUSTOM) fill(ratio)
    }, { values: [...RATIOS, CUSTOM], serialize: false })
    list.serialize = false
    // above the numbers it fills in
    node.widgets.splice(node.widgets.indexOf(x), 0, node.widgets.pop())

    const match = () => {
      const ratio = `${x.value}:${y.value}`
      list.value = RATIOS.includes(ratio) ? ratio : CUSTOM
    }
    for (const widget of [x, y]) {
      const callback = widget.callback
      widget.callback = function (...args) {
        callback?.apply(this, args)
        match()
      }
    }
    // a workflow puts its numbers in without telling the widgets, then configures the node
    const onConfigure = node.onConfigure
    node.onConfigure = function (...args) {
      onConfigure?.apply(this, args)
      match()
    }
    // what a run picked from a picture
    const onExecuted = node.onExecuted
    node.onExecuted = function (output) {
      onExecuted?.apply(this, arguments)
      if (!output?.aspect_ratio) return
      fill(output.aspect_ratio[0])
      match()
    }
    match()
  }
})
