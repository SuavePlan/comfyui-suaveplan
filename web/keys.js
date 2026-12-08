import { api } from '../../scripts/api.js'
import { app } from '../../scripts/app.js'
import { removePicture, showPictures } from './picture.js'

// What the encrypted image nodes show, and restoring a workflow from an encrypted picture

// the button each node gets, labelled from the state of the keys
const BUTTONS = {
  SuaveplanLoadImage: {
    name: 'key',
    label: ({ unlocked }) => (unlocked ? 'Lock key' : 'Unlock key'),
    onClick: toggleKey
  },
  SuaveplanSaveImage: {
    name: 'encryption',
    label: ({ encryption }) => `Encryption: ${encryption ? 'Enabled' : 'Disabled'}`,
    onClick: refreshButtons
  }
}

export async function keyState() {
  return (await api.fetchApi('/suaveplan/key')).json()
}

function showState(node, state) {
  const { name, label } = BUTTONS[node.comfyClass]
  node.widgets.find((widget) => widget.name === name).label = label(state)
  node.setDirtyCanvas(true, true)
}

// whether the key was unlocked at the last look, for the loaders' pictures to follow. null before the first look, which is
// told whatever it finds: the key button looks for itself as the page loads, and may be showing an unlocked key
let unlocked = null
// what is called, with the state of the keys, when the key locks or unlocks
const lockWatchers = []

export function watchLock(callback) {
  lockWatchers.push(callback)
}

export async function refreshButtons() {
  const state = await keyState()
  for (const graph of [app.rootGraph, ...app.rootGraph.subgraphs.values()]) {
    graph.nodes.filter((node) => node.comfyClass in BUTTONS).forEach((node) => showState(node, state))
  }
  if (state.unlocked === unlocked) return
  unlocked = state.unlocked
  showPictures()
  lockWatchers.forEach((callback) => callback(state))
}

// ComfyUI's own prompt shows what is typed, and its dialogs open behind a modal one, so questions are asked here.
// Gives the typed password, or true when none is asked for, and null on Cancel.
export function ask(question, action, withPassword = true) {
  const dialog = document.createElement('dialog')
  dialog.style.cssText = 'margin: auto; max-width: 30rem; padding: 1rem; background: var(--comfy-menu-bg); ' +
    'color: var(--fg-color); border: 1px solid var(--border-color)'
  dialog.innerHTML = `
    <form method="dialog">
      <p></p>
      ${withPassword ? '<input type="password" autocomplete="current-password" autofocus>' : ''}
      <button value="yes"></button>
      <button value="" ${withPassword ? '' : 'autofocus'}>Cancel</button>
    </form>`
  dialog.querySelector('p').textContent = question
  dialog.querySelector('button').textContent = action
  document.body.append(dialog)
  dialog.showModal()
  return new Promise((resolve) => {
    dialog.addEventListener('close', () => {
      dialog.remove()
      resolve(dialog.returnValue === 'yes' ? (dialog.querySelector('input')?.value ?? true) : null)
    })
  })
}

function showError(detail) {
  app.extensionManager.toast.add({ severity: 'error', summary: 'SuavePlan', detail, life: 8000 })
}

// The node keeps drawing its last picture, which with the preview turned off would pass for the latest one
function dropPictureWhenOff(node, preview) {
  const callback = preview.callback
  preview.callback = function (shown, ...rest) {
    callback?.call(this, shown, ...rest)
    if (!shown) removePicture(node)
  }
}

// asks for the password; true once the key is open
export async function unlockKey() {
  if (!(await keyState()).keys) {
    showError('No keys yet. Add them with the key button in the top bar.')
    return false
  }
  const password = await ask('Password for the SuavePlan private key', 'Unlock')
  if (password === null) return false
  const response = await api.fetchApi('/suaveplan/unlock', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password })
  })
  if (!response.ok) showError((await response.json()).error)
  await refreshButtons()
  return response.ok
}

async function toggleKey() {
  if (!(await keyState()).unlocked) return unlockKey()
  await api.fetchApi('/suaveplan/lock', { method: 'POST' })
  await refreshButtons()
}

// an encrypted picture has the marker chunk right after its PNG header, whatever the file is called
async function isSealed(file) {
  return (await file.slice(37, 41).text()) === 'spSl' || isCopy(file)
}

// A copy made of the picture rather than of the file has lost the marker and is known by its first pixels, as in
// image_formats.py. Noise is a square PNG that does not compress, which spares opening nearly every other file.
async function isCopy(file) {
  const head = new DataView(await file.slice(0, 24).arrayBuffer())
  if (head.byteLength < 24 || head.getUint32(0) !== 0x89504e47) return false
  const side = head.getUint32(16)
  if (head.getUint32(20) !== side || file.size < 3 * side ** 2) return false
  // ComfyUI may still find a workflow in a picture the browser cannot open
  const picture = await createImageBitmap(file, { colorSpaceConversion: 'none' }).catch(() => null)
  if (!picture) return false
  const context = new OffscreenCanvas(3, 1).getContext('2d')
  context.drawImage(picture, 0, 0)
  // three bytes a pixel in the file; the canvas adds a fourth, for transparency
  const bytes = context.getImageData(0, 0, 3, 1).data.filter((_, i) => i % 4 !== 3)
  return /^SPSEAL[12]:/.test(String.fromCharCode(...bytes))
}

// The workflow of an encrypted picture, as a file ComfyUI can open. The picture itself stays on the server.
async function sealedWorkflow(file) {
  const send = () => api.fetchApi('/suaveplan/workflow', { method: 'POST', body: file })
  let response = await send()
  if (response.status === 423) {
    if (!(await unlockKey())) return null
    response = await send()
  }
  const answer = await response.json()
  if (!response.ok) {
    showError(answer.error)
    return null
  }
  const name = file.name.replace(/\.png$/i, '')
  return new File([answer.workflow ?? answer.prompt], `${name}.json`, { type: 'application/json' })
}

app.registerExtension({
  name: 'suaveplan.keys',

  setup() {
    // a restarted server is locked again
    api.addEventListener('reconnected', refreshButtons)
    // a public key may have been added or removed since the page was loaded
    api.addEventListener('execution_start', refreshButtons)
    // The lock also changes by itself, when its time runs out, and from other tabs. A browser slows the looking of
    // a hidden page, so a page looks again as soon as it is shown.
    setInterval(refreshButtons, 5000)
    document.addEventListener('visibilitychange', refreshButtons)

    // ComfyUI would take a dropped or opened encrypted picture for an ordinary one and upload its noise
    const handleFile = app.handleFile
    app.handleFile = async function (file, ...rest) {
      if (!(await isSealed(file))) return handleFile.call(this, file, ...rest)
      const workflow = await sealedWorkflow(file)
      if (workflow) return handleFile.call(this, workflow, ...rest)
    }
  },

  nodeCreated(node) {
    const spec = BUTTONS[node.comfyClass]
    if (!spec) return
    const button = node.addWidget('button', spec.name, null, spec.onClick, { serialize: false })
    // neither saved with the workflow nor sent with the prompt
    button.serialize = false
    button.label = spec.label({})
    keyState().then((state) => showState(node, state))
    const preview = node.widgets.find((widget) => widget.name === 'preview')
    if (preview) dropPictureWhenOff(node, preview)
  }
})
