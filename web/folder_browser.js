import { api } from '../../scripts/api.js'
import { crumbs } from './popup_model.js'

// A dialog for choosing a folder of the computer ComfyUI runs on. Only the server can see its folders, so it lists
// them, and never any file names. Refused ones stay on the list, greyed with the reason, since a folder that is
// refused may still hold folders that are not.

const MARKUP = `
  <style>
    .suaveplan-browser { margin: auto; width: min(34rem, 92vw); max-height: 90vh; overflow: auto; padding: 1rem;
      border-radius: 8px; background: var(--comfy-menu-bg); color: var(--fg-color); border: 1px solid var(--border-color) }
    .suaveplan-browser button { padding: 0.25rem 0.5rem; border-radius: 4px; cursor: pointer;
      background: var(--comfy-input-bg); color: var(--input-text); border: 1px solid var(--border-color) }
    .suaveplan-browser button:disabled { cursor: default; opacity: 0.5 }
    .suaveplan-browser .row { display: flex; flex-wrap: wrap; gap: 0.4rem; align-items: center; margin: 0.5rem 0 }
    .suaveplan-browser ul { list-style: none; margin: 0.5rem 0; padding: 0; max-height: 45vh; overflow: auto }
    .suaveplan-browser li button { width: 100%; text-align: left; border-color: transparent; background: none }
    .suaveplan-browser li.refused button { opacity: 0.5 }
    .suaveplan-browser li small { display: block; opacity: 0.8 }
    .suaveplan-browser .error { color: var(--error-text, #ff7b7b) }
  </style>
  <div class="row" data-crumbs></div>
  <div class="row"><button type="button" data-up>Up</button></div>
  <ul data-folders></ul>
  <p class="error" data-message role="status"></p>
  <div class="row"><button type="button" data-use>Use this folder</button><button type="button" data-cancel>Cancel</button></div>`

async function list(path) {
  const response = await api.fetchApi(`/suaveplan/folder/browse?path=${encodeURIComponent(path)}`)
  const answer = await response.json()
  if (!response.ok) throw new Error(answer.error)
  return answer
}

// The folder chosen, or null. It starts at `start` and, if that is no folder, at the output folder.
export function chooseFolder(start) {
  const dialog = document.createElement('dialog')
  dialog.className = 'suaveplan-browser'
  dialog.innerHTML = MARKUP
  const $ = (selector) => dialog.querySelector(selector)
  let here

  async function show(path) {
    $('[data-message]').textContent = ''
    try {
      here = await list(path)
    } catch (error) {
      // a start that is no folder begins at the output folder instead
      if (!here && path) await show('')
      $('[data-message]').textContent = error.message
      return
    }
    const separator = here.path.includes('\\') ? '\\' : '/'
    $('[data-crumbs]').replaceChildren(...crumbs(here.path).map(({ name, path: target }) => {
      const button = document.createElement('button')
      button.type = 'button'
      button.textContent = name
      button.onclick = () => show(target)
      return button
    }))
    $('[data-up]').disabled = here.parent === null
    $('[data-use]').disabled = Boolean(here.refused)
    $('[data-message]').textContent = here.refused ?? ''
    $('[data-folders]').replaceChildren(...here.folders.map(({ name, refused }) => {
      const item = document.createElement('li')
      const button = document.createElement('button')
      button.type = 'button'
      button.textContent = name
      // a link is not followed, so there is nothing to open
      button.disabled = refused === 'A link, not followed'
      button.onclick = () => show(here.path + (here.path.endsWith(separator) ? '' : separator) + name)
      item.append(button)
      if (refused) {
        item.className = 'refused'
        const reason = document.createElement('small')
        reason.textContent = refused
        button.append(reason)
      }
      return item
    }))
  }

  return new Promise((resolve) => {
    let chosen = null
    $('[data-up]').onclick = () => show(here.parent)
    $('[data-use]').onclick = () => {
      chosen = here.path
      dialog.close()
    }
    $('[data-cancel]').onclick = () => dialog.close()
    dialog.addEventListener('close', () => {
      dialog.remove()
      resolve(chosen)
    })
    document.body.append(dialog)
    dialog.showModal()
    show(start)
  })
}
