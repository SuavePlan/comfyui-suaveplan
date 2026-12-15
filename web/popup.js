import { api } from '../../scripts/api.js'
import { app } from '../../scripts/app.js'
import { chooseFolder } from './folder_browser.js'
import { ask, keyState, refreshButtons, watchLock } from './keys.js'
import {
  LOCK_CHOICES, canEncrypt, confirmation, encryptsLine, folderEnabled, folderNote, jobSummary, keyLine, keysOpen,
  nothingToChange, statusLine
} from './popup_model.js'

// The popup behind the key button in the top bar: opening the key, the folder jobs, and the keys themselves

const MARKUP = `
  <style>
    .suaveplan-keys { margin: auto; width: min(40rem, 94vw); max-height: 92vh; overflow: auto; padding: 1rem;
      border-radius: 8px; background: var(--comfy-menu-bg); color: var(--fg-color); border: 1px solid var(--border-color) }
    .suaveplan-keys :is(textarea, input:not([type=checkbox]), select, button) { padding: 0.25rem 0.5rem; border-radius: 4px;
      background: var(--comfy-input-bg); color: var(--input-text); border: 1px solid var(--border-color) }
    .suaveplan-keys button { cursor: pointer }
    .suaveplan-keys button:disabled { cursor: default; opacity: 0.5 }
    .suaveplan-keys [hidden] { display: none !important }
    .suaveplan-keys section, .suaveplan-keys details { margin: 0.8rem 0; padding: 0.2rem 0.8rem 0.6rem;
      border: 1px solid var(--border-color); border-radius: 6px }
    .suaveplan-keys h3, .suaveplan-keys summary { margin: 0.5rem 0; font-size: 1rem; font-weight: bold; cursor: default }
    .suaveplan-keys .row { display: flex; flex-wrap: wrap; gap: 0.6rem 0.8rem; align-items: center; margin: 1rem 0 }
    .suaveplan-keys form { display: flex; flex-direction: column; gap: 1rem; margin: 1rem 0 }
    .suaveplan-keys form > .row { margin: 0 }
    .suaveplan-keys form.row { flex-direction: row; align-items: flex-end }
    .suaveplan-keys label { display: flex; flex-direction: column; gap: 0.3rem }
    .suaveplan-keys label.inline { flex-direction: row; align-items: center }
    .suaveplan-keys fieldset { min-width: 0; margin: 0; padding: 0; border: 0 }
    .suaveplan-keys .grow { flex: 1 1 12rem; min-width: 0 }
    .suaveplan-keys input[type=number] { width: 6rem }
    .suaveplan-keys textarea { font-family: monospace; resize: vertical }
    .suaveplan-keys .end { margin-left: auto }
    .suaveplan-keys .message { min-height: 1.2em; margin: 0.4rem 0 0 }
    .suaveplan-keys .message.error { color: var(--error-text, #ff7b7b) }
    .suaveplan-keys .message.success { color: var(--success-text, #7bd88f) }
    .suaveplan-keys [data-status][data-state="Unlocked"] { color: #7bd88f }
    .suaveplan-keys [data-status][data-state="Locked"] { color: #f0b84d }
    .suaveplan-keys .callout { margin: 0.5rem 0; padding: 0.6rem; border: 2px solid #f0b84d; border-radius: 6px;
      background: rgba(240, 184, 77, 0.12) }
    .suaveplan-keys .callout textarea { width: 100%; box-sizing: border-box }
  </style>
  <div class="row"><strong>SuavePlan keys</strong><span class="end" data-status></span>
    <button type="button" data-close>Close</button></div>

  <section data-section="session">
    <h3>Session</h3>
    <p data-no-keys>No keys yet. Set them up under Keys below.</p>
    <form class="row" data-form="session">
      <label data-session-password hidden>Password <input type="password" name="password" autocomplete="current-password"></label>
      <button data-lock>Unlock</button>
    </form>
    <div class="row"><label class="inline">Lock <select name="lock_after"></select></label>
      <small>Saved as soon as you choose.</small></div>
    <p class="message" role="status"></p>
  </section>

  <section data-section="folder">
    <h3>Folder</h3>
    <p data-folder-note></p>
    <fieldset data-folder-controls>
      <div class="row">
        <input class="grow" type="text" name="folder" aria-label="Folder" spellcheck="false" placeholder="ComfyUI's output folder">
        <button type="button" data-action="browse" data-needs-unlock>Browse…</button>
      </div>
      <div class="row">
        <label class="inline"><input type="checkbox" name="subfolders" checked> Include subfolders</label>
        <label class="inline"><input type="checkbox" name="hide_names"> Hide file names</label>
      </div>
      <div class="row">
        <label class="inline grow">Types <input class="grow" type="text" name="types" spellcheck="false"></label>
        <button type="button" data-action="reset-types">Reset</button>
      </div>
      <div class="row"><label class="inline">Skip files over <input type="number" name="max_mb" min="1" step="1"> MB</label></div>
      <div class="row">
        <button type="button" data-action="encrypt">Encrypt folder</button>
        <button type="button" data-action="decrypt" data-needs-unlock>Decrypt folder</button>
        <button type="button" data-action="upgrade" data-needs-unlock>Upgrade sealed files</button>
      </div>
    </fieldset>
    <div class="row" data-job hidden><span data-progress></span><button type="button" data-action="cancel">Cancel</button></div>
    <p class="message" role="status"></p>
  </section>

  <details data-section="keys">
    <summary>Keys</summary>
    <p><span data-key-line></span> · <span data-encrypts-line></span></p>
    <form data-form="public">
      <label>Public key <textarea name="public_key" rows="2" spellcheck="false"></textarea></label>
      <label data-needs-password>Password <input type="password" name="password" autocomplete="current-password"></label>
      <div class="row"><button>Set public key</button><button type="button" data-action="clear-public">Clear public key</button></div>
    </form>
    <div class="row">
      <button type="button" data-open="generate">Generate new keys</button>
      <button type="button" data-open="import">Import private key…</button>
      <button type="button" data-open="change" data-needs-password>Change password…</button>
    </div>
    <form data-form="generate" hidden>
      <label>New password <input type="password" name="new_password" autocomplete="new-password"></label>
      <label>Repeat new password <input type="password" name="repeat" autocomplete="new-password"></label>
      <label data-needs-password>Current password <input type="password" name="password" autocomplete="current-password"></label>
      <div class="row"><button>Generate keys</button></div>
    </form>
    <form data-form="import" hidden>
      <label>Private key <textarea name="private_key" rows="2" spellcheck="false"></textarea></label>
      <label>New password <input type="password" name="new_password" autocomplete="new-password"></label>
      <label>Repeat new password <input type="password" name="repeat" autocomplete="new-password"></label>
      <label data-needs-password>Current password <input type="password" name="password" autocomplete="current-password"></label>
      <div class="row"><button>Import private key</button></div>
    </form>
    <form data-form="change" hidden>
      <label>Current password <input type="password" name="password" autocomplete="current-password"></label>
      <label>New password <input type="password" name="new_password" autocomplete="new-password"></label>
      <label>Repeat new password <input type="password" name="repeat" autocomplete="new-password"></label>
      <div class="row"><button>Change password</button></div>
    </form>
    <div class="callout" data-backup hidden>
      <p>Your new private key. Copy it somewhere safe now: it is not shown again.</p>
      <textarea aria-label="New private key" rows="2" spellcheck="false" readonly></textarea>
      <div class="row"><button type="button" data-action="copy-backup">Copy</button>
        <label class="inline"><input type="checkbox" data-saved> I saved it</label></div>
    </div>
    <p class="message" role="status"></p>
  </details>`

async function request(path, body) {
  const response = await api.fetchApi(`/suaveplan/${path}`, body && {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  })
  const answer = await response.json()
  if (!response.ok) throw new Error(answer.error)
  return answer
}

async function openPopup() {
  const dialog = document.createElement('dialog')
  dialog.className = 'suaveplan-keys'
  dialog.innerHTML = MARKUP
  const $ = (selector) => dialog.querySelector(selector)
  const $$ = (selector) => dialog.querySelectorAll(selector)
  const form = (name) => $(`form[data-form="${name}"]`)
  const value = (formName, name) => form(formName).elements[name].value
  const box = (name) => $(`[data-section="folder"] [name="${name}"]`)
  const folderSection = $('[data-section="folder"]')
  let state
  let defaultTypes
  let filling

  // each section says what happened in its own line
  function report(element, text, failed = false) {
    const line = element.closest('[data-section]').querySelector('.message')
    line.textContent = text
    line.className = `message ${text ? (failed ? 'error' : 'success') : ''}`
  }

  // every action reports in the section it belongs to
  async function run(element, action) {
    report(element, '')
    try {
      report(element, (await action()) ?? '')
    } catch (error) {
      report(element, error.message, true)
    }
    refreshButtons()
  }

  // the lock changes on its own when its minutes run out
  function showStatus(latest) {
    state = latest
    $('[data-status]').textContent = `● ${statusLine(state)}`
    $('[data-status]').dataset.state = statusLine(state)
    $('[data-lock]').textContent = state.unlocked ? 'Lock' : 'Unlock'
    $('[data-lock]').hidden = !state.keys
    $('[data-no-keys]').hidden = state.keys
    $('[data-session-password]').hidden = state.unlocked || !state.keys
    for (const element of $$('[data-needs-password]')) element.hidden = !state.keys
    $('[data-key-line]').textContent = keyLine(state)
    $('[data-encrypts-line]').textContent = encryptsLine(state)
    $('[data-folder-note]').hidden = folderEnabled(state)
    $('[data-folder-note]').textContent = folderNote(state)
    $('[data-folder-controls]').disabled = !canEncrypt(state)
    for (const element of $$('[data-needs-unlock]')) element.disabled = !folderEnabled(state)
    // the folder box starts as the output folder, each time the popup opens
    if (folderEnabled(state) && !box('folder').value && !filling) {
      filling = true
      run(folderSection, fillFolder).finally(() => { filling = false })
    }
  }

  // the boxes follow the stored keys once those have changed
  function showKeys(latest) {
    showStatus(latest)
    for (const element of $$('form input[type="password"], form textarea')) element.value = ''
    form('public').elements.public_key.value = state.public_key
    form('public').elements.public_key.placeholder = 'None: Save Image writes nothing until a public key is set.'
    for (const name of ['generate', 'import', 'change']) form(name).hidden = true
    $('select[name="lock_after"]').value = state.lock_after
  }

  function openForm(name) {
    for (const other of ['generate', 'import', 'change']) form(other).hidden = other !== name
    form(name).querySelector('input, textarea').focus()
  }

  function newPassword(formName) {
    if (value(formName, 'new_password') !== value(formName, 'repeat')) throw new Error('The new passwords do not match.')
    return value(formName, 'new_password')
  }

  const replacing = (what) => ask(`Replace your ${what}? What was encrypted to the old public key opens only with a copy ` +
    'of its private key.', 'Replace', false)

  async function fillFolder() {
    box('folder').value = (await request('folder/browse?path=')).path
  }

  function showSettings(settings) {
    box('types').value = settings.types.join(',')
    box('max_mb').value = settings.max_mb
    box('hide_names').checked = settings.hide_names
  }

  async function loadSettings() {
    const settings = await request('folder/settings')
    defaultTypes = settings.default_types
    showSettings(settings)
  }

  // the server cleans the list and refuses what must not be encrypted, so what it gives back is what is shown
  async function saveSettings() {
    const settings = await request('folder/settings', {
      types: box('types').value,
      max_mb: Number(box('max_mb').value),
      hide_names: box('hide_names').checked
    })
    showSettings(settings)
    return settings
  }

  async function followFolderJob() {
    $('[data-job]').hidden = false
    try {
      let job = await request('folder')
      while (job.running && dialog.isConnected) {
        $('[data-progress]').textContent = `${job.done} of ${job.total} done`
        await new Promise((resolve) => setTimeout(resolve, 500))
        job = await request('folder')
      }
      return jobSummary(job)
    } finally {
      $('[data-job]').hidden = true
    }
  }

  async function changeFolder(action) {
    const settings = await saveSettings()
    const folder = box('folder').value.trim()
    const subfolders = box('subfolders').checked
    const { found } = await request(`folder?${new URLSearchParams({ action, folder, subfolders: Number(subfolders) })}`)
    if (!found.count) return nothingToChange({ action, found, limitMb: settings.max_mb })
    const password = await ask(confirmation({ action, folder: found.folder, found, hideNames: settings.hide_names,
      limitMb: settings.max_mb }), `${action[0].toUpperCase()}${action.slice(1)}`, action === 'decrypt')
    if (password === null) return
    await request('folder', { action, password: password === true ? '' : password, folder, subfolders })
    return followFolderJob()
  }

  const actions = {
    async session() {
      const answer = state.unlocked
        ? await request('lock', {})
        : await request('unlock', { password: value('session', 'password') })
      showStatus(answer)
      form('session').elements.password.value = ''
      return answer.unlocked ? 'Unlocked.' : 'Locked.'
    },
    async public() {
      const saved = await request('keys', { public_key: value('public', 'public_key'), private_key: '', new_password: '',
        password: value('public', 'password') })
      showKeys(saved)
      return saved.warning || 'Public key set.'
    },
    async 'clear-public'() {
      const password = await ask('Clear the public key? Save Image will then stop with a message until a public key is set. ' +
        'What is already encrypted stays as it is.', 'Clear', state.keys)
      if (password === null) return
      showKeys(await request('keys/clear', { key: 'public', password: password === true ? '' : password }))
      return 'Public key cleared.'
    },
    async generate() {
      const new_password = newPassword('generate')
      if ((state.keys || state.encryption) && !(await replacing('keys'))) return
      const generated = await request('keys/generate', { new_password, password: value('generate', 'password') })
      showKeys(generated)
      $('[data-backup]').hidden = false
      $('[data-backup] textarea').value = generated.private_key
      $('[data-saved]').checked = false
      // the box is at the bottom of a long window, below what was in view when Generate was pressed
      $('[data-backup]').scrollIntoView({ block: 'center' })
      return 'New keys stored.'
    },
    async import() {
      const new_password = newPassword('import')
      const private_key = value('import', 'private_key').trim()
      if (!private_key) throw new Error('Paste the private key to import.')
      if (state.keys && !(await replacing('private key'))) return
      const saved = await request('keys', { public_key: '', private_key, new_password, password: value('import', 'password') })
      showKeys(saved)
      return saved.warning || 'Private key imported.'
    },
    async change() {
      const new_password = newPassword('change')
      const saved = await request('keys', { public_key: state.public_key, private_key: '', new_password,
        password: value('change', 'password') })
      showKeys(saved)
      return saved.warning || 'Password changed.'
    },
    async 'copy-backup'() {
      await navigator.clipboard.writeText($('[data-backup] textarea').value)
      return 'Copied.'
    },
    async browse() {
      const chosen = await chooseFolder(box('folder').value.trim())
      if (chosen) box('folder').value = chosen
    },
    async 'reset-types'() {
      box('types').value = defaultTypes
      await saveSettings()
      return 'Types reset.'
    },
    async cancel() {
      await request('folder/cancel', {})
    },
    encrypt: () => changeFolder('encrypt'),
    decrypt: () => changeFolder('decrypt'),
    upgrade: () => changeFolder('upgrade')
  }

  $('[data-close]').onclick = () => dialog.close()
  for (const button of $$('[data-action]')) button.onclick = () => run(button, actions[button.dataset.action])
  for (const element of $$('form')) {
    element.onsubmit = (event) => {
      event.preventDefault()
      run(element, actions[element.dataset.form])
    }
  }
  for (const button of $$('[data-open]')) button.onclick = () => openForm(button.dataset.open)
  $('[data-saved]').onchange = (event) => {
    if (!event.target.checked) return
    $('[data-backup]').hidden = true
    $('[data-backup] textarea').value = ''
  }
  for (const name of ['types', 'max_mb', 'hide_names']) {
    box(name).onchange = () => run(box(name), async () => {
      await saveSettings()
      return 'Saved.'
    })
  }
  const lockAfter = $('select[name="lock_after"]')
  for (const [choice, label] of Object.entries(LOCK_CHOICES)) lockAfter.add(new Option(label, choice))
  lockAfter.onchange = () => run(lockAfter, async () => {
    showStatus(await request('lock_after', { lock_after: lockAfter.value }))
    return `Saved: the key locks ${LOCK_CHOICES[lockAfter.value]}.`
  })

  showKeys(await keyState())
  $('[data-section="keys"]').open = keysOpen(state)
  await run(folderSection, loadSettings)
  const timer = setInterval(async () => showStatus(await keyState()), 5000)
  dialog.addEventListener('close', () => {
    clearInterval(timer)
    dialog.remove()
  })
  document.body.append(dialog)
  dialog.showModal()
  // focus follows what is needed first
  if (!state.keys) openForm('generate')
  else if (!state.unlocked) form('session').elements.password.focus()
  if ((await request('folder')).running) run(folderSection, followFolderJob)
}

// the key button in the top bar is red while the key is locked and green while it is unlocked
const KEY_BUTTON_STYLE = `
  <style>
    .suaveplan-key-button i { color: #ef4444 }
    .suaveplan-unlocked .suaveplan-key-button i { color: #22c55e }
  </style>`

const showLock = ({ unlocked }) => document.documentElement.classList.toggle('suaveplan-unlocked', unlocked)

app.registerExtension({
  name: 'suaveplan.popup',
  actionBarButtons: [{ icon: 'pi pi-key', tooltip: 'SuavePlan keys', class: 'suaveplan-key-button', onClick: openPopup }],

  async setup() {
    document.head.insertAdjacentHTML('beforeend', KEY_BUTTON_STYLE)
    watchLock(showLock)
    showLock(await keyState())
  }
})
