import { api } from '../../scripts/api.js'
import { app } from '../../scripts/app.js'
import { VIEWABLE, createGallery, sealedAndShown, tileKind, trail } from './gallery_model.js'
import { ask, unlockKey, watchLock } from './keys.js'
import { formatSize } from './popup_model.js'

// The gallery behind the images button in the top bar: the output folder as tiles, where a picture opens large and video
// and audio play. A sealed file is shown, and named, only while the key is unlocked. What is shown is held as object URLs
// in this page's memory and nowhere else.

const ICONS = { folder: 'pi-folder', file: 'pi-file', picture: 'pi-image', video: 'pi-play', audio: 'pi-volume-up',
  locked: 'pi-lock', other: 'pi-lock', unreadable: 'pi-exclamation-triangle' }
// a sealed file that is not shown says why, and nothing of its name
const LOCK_TEXT = { locked: 'Locked', other: 'Sealed with another key', unreadable: 'Cannot be read' }

const MARKUP = `
  <style>
    .suaveplan-gallery { margin: auto; width: min(72rem, 96vw); height: 90vh; padding: 1rem; position: fixed;
      border-radius: 8px; background: var(--comfy-menu-bg); color: var(--fg-color); border: 1px solid var(--border-color) }
    .suaveplan-gallery[open] { display: flex; flex-direction: column; gap: 0.5rem }
    .suaveplan-gallery :is(input, select, button) { padding: 0.25rem 0.5rem; border-radius: 4px; cursor: pointer;
      background: var(--comfy-input-bg); color: var(--input-text); border: 1px solid var(--border-color) }
    .suaveplan-gallery input { cursor: text }
    .suaveplan-gallery button:disabled { cursor: default; opacity: 0.5 }
    .suaveplan-gallery [hidden] { display: none !important }
    .suaveplan-gallery .bar { display: flex; flex-wrap: wrap; gap: 0.4rem; align-items: center }
    .suaveplan-gallery .end { margin-left: auto }
    .suaveplan-gallery .banner { padding: 0.4rem 0.6rem; border: 2px solid #f0b84d; border-radius: 6px;
      background: rgba(240, 184, 77, 0.12) }
    .suaveplan-gallery .message { margin: 0; min-height: 1.2em; color: var(--error-text, #ff7b7b) }
    .suaveplan-gallery .grid { flex: 1; overflow: auto; display: grid; align-content: start; gap: 0.6rem;
      grid-template-columns: repeat(auto-fill, minmax(9rem, 1fr)) }
    .suaveplan-gallery .tile { position: relative; min-width: 0 }
    .suaveplan-gallery .card { display: flex; flex-direction: column; gap: 0.2rem; padding: 0.3rem; width: 100%; text-align: left;
      border-color: transparent; background: none; min-width: 0 }
    .suaveplan-gallery .mark { position: absolute; top: 0.5rem; left: 0.5rem; padding: 0.25rem; border-radius: 4px;
      background: rgba(0, 0, 0, 0.7); font-size: 0.8rem; pointer-events: none }
    .suaveplan-gallery .actions { position: absolute; top: 0.5rem; right: 0.5rem; display: flex; gap: 0.25rem; opacity: 0 }
    .suaveplan-gallery .tile:hover .actions, .suaveplan-gallery .tile:focus-within .actions { opacity: 1 }
    @media (hover: none) { .suaveplan-gallery .actions { opacity: 1 } }
    .suaveplan-gallery .thumb { position: relative; display: flex; align-items: center; justify-content: center; aspect-ratio: 1;
      overflow: hidden; border-radius: 4px; background: var(--comfy-input-bg); font-size: 2rem }
    .suaveplan-gallery .thumb img { max-width: 100%; max-height: 100%; object-fit: contain }
    .suaveplan-gallery .thumb img + i { position: absolute; padding: 0.6rem; border-radius: 50%; background: rgba(0, 0, 0, 0.6);
      color: #fff; font-size: 1rem }
    .suaveplan-gallery .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
    .suaveplan-gallery .tile small { opacity: 0.7 }
    .suaveplan-gallery .sentinel { grid-column: 1 / -1; height: 1px }
    .suaveplan-gallery .viewer { position: absolute; inset: 0; z-index: 1; display: flex; flex-direction: column; gap: 0.5rem;
      padding: 1rem; background: rgba(0, 0, 0, 0.97) }
    .suaveplan-gallery .stage { flex: 1; min-height: 0; display: flex; gap: 0.5rem; align-items: center }
    .suaveplan-gallery .stage :is(img, video) { flex: 1; min-width: 0; max-height: 100%; object-fit: contain }
    .suaveplan-gallery .stage button { font-size: 1.5rem }
  </style>
  <div class="bar">
    <button type="button" data-up>Up</button><span class="bar" data-crumbs></span>
    <label class="end">Sort <select data-sort><option value="date">Newest first</option><option value="name">Name</option></select></label>
    <input type="search" data-search placeholder="Search names" aria-label="Search names">
    <button type="button" data-close>Close</button>
  </div>
  <div class="banner bar" data-banner hidden>
    <span>The key is locked: sealed files show no names or thumbnails.</span>
    <button type="button" data-unlock>Unlock</button>
  </div>
  <p class="message" data-message role="status"></p>
  <div class="grid" data-grid></div>
  <div class="viewer" data-viewer hidden>
    <div class="bar"><span data-viewer-name></span><span data-viewer-note></span>
      <button class="end" type="button" data-viewer-workflow><i class="pi pi-sitemap"></i> Open workflow</button>
      <button type="button" data-viewer-delete><i class="pi pi-trash"></i> Delete</button>
      <button type="button" data-viewer-close>Close</button></div>
    <div class="stage">
      <button type="button" data-previous aria-label="Previous">&lsaquo;</button>
      <img data-viewer-image alt="">
      <video data-viewer-player controls autoplay></video>
      <button type="button" data-next aria-label="Next">&rsaquo;</button>
    </div>
  </div>`

async function getJson(url, options) {
  const response = await api.fetchApi(url, options)
  const answer = await response.json()
  if (!response.ok) throw new Error(answer.error)
  return answer
}

async function getBlob(url) {
  // a server that is restarting gives no answer
  const response = await api.fetchApi(url).catch(() => null)
  return response?.ok ? response.blob() : null
}

// what the open gallery does when the key locks or unlocks
let relock = null

function openGallery() {
  const dialog = document.createElement('dialog')
  dialog.className = 'suaveplan-gallery'
  dialog.innerHTML = MARKUP
  const $ = (selector) => dialog.querySelector(selector)
  const grid = $('[data-grid]')
  // plays audio as well as video
  const player = $('[data-viewer-player]')
  const gallery = createGallery({ getJson, getBlob, makeUrl: (blob) => URL.createObjectURL(blob),
    revokeUrl: (url) => URL.revokeObjectURL(url) })
  const { state } = gallery
  const sentinel = document.createElement('div')
  sentinel.className = 'sentinel'
  // a listing is drawn only if no other has been asked for since
  let version = 0
  let viewing = null
  let typing

  const message = (text) => { $('[data-message]').textContent = text }

  // thumbnails are fetched as their tiles come into view, and the next page when the end is
  const observer = new IntersectionObserver((seen) => {
    for (const { target, isIntersecting } of seen) {
      if (!isIntersecting) continue
      observer.unobserve(target)
      if (target === sentinel) loadMore().catch((error) => message(error.message))
      else showThumbnail(target)
    }
  }, { root: grid, rootMargin: '200px' })

  async function showThumbnail(tile) {
    const url = await gallery.thumb(tile.entry)
    // the grid may have been emptied or drawn again meanwhile
    if (!tile.isConnected) return
    const box = tile.querySelector('.thumb')
    const video = tile.entry.media === 'video'
    const unreadable = () => { box.innerHTML = `<i class="pi ${ICONS.unreadable}"></i>` }
    if (!url) {
      // a video with no frame to show may still play, and keeps its icon
      if (!video) unreadable()
      return
    }
    // a file called a picture may be none
    const image = document.createElement('img')
    image.alt = ''
    image.onerror = unreadable
    image.src = url
    // a video's icon stays over its first frame, to tell it from a picture
    if (video) box.prepend(image)
    else box.replaceChildren(image)
  }

  function iconButton(icon, label, onClick) {
    const button = document.createElement('button')
    button.type = 'button'
    button.title = label
    button.setAttribute('aria-label', label)
    button.innerHTML = `<i class="pi ${icon}"></i>`
    button.onclick = onClick
    return button
  }

  function makeTile(entry) {
    const kind = tileKind(entry, state.unlocked)
    const tile = document.createElement('div')
    tile.className = 'tile'
    const card = document.createElement('button')
    card.type = 'button'
    card.className = 'card'
    const thumb = document.createElement('span')
    thumb.className = 'thumb'
    thumb.innerHTML = `<i class="pi ${ICONS[kind]}"></i>`
    const name = document.createElement('span')
    name.className = 'name'
    name.textContent = LOCK_TEXT[kind] ?? entry.label ?? entry.name
    const detail = document.createElement('small')
    const when = new Date(entry.mtime * 1000).toLocaleString()
    detail.textContent = entry.kind === 'folder' ? when : `${when} · ${formatSize(entry.size)}`
    card.title = name.textContent
    card.append(thumb, name, detail)
    tile.append(card)
    if (sealedAndShown(entry, state.unlocked)) {
      const mark = document.createElement('i')
      mark.className = 'pi pi-lock mark'
      mark.setAttribute('role', 'img')
      mark.setAttribute('aria-label', 'Encrypted')
      tile.append(mark)
    }
    if (kind === 'folder') card.onclick = () => go(state.path ? `${state.path}/${entry.name}` : entry.name)
    if (VIEWABLE.includes(kind)) {
      tile.entry = entry
      card.onclick = () => view(entry)
      const actions = document.createElement('span')
      actions.className = 'actions'
      actions.append(iconButton('pi-sitemap', 'Open the workflow in a new tab', () => openWorkflow(entry)),
        iconButton('pi-trash', 'Delete', () => remove(entry)))
      tile.append(actions)
      // sound has no thumbnail
      if (kind !== 'audio') observer.observe(tile)
    }
    return tile
  }

  function fill(from) {
    sentinel.remove()
    grid.append(...state.entries.slice(from).map(makeTile))
    if (state.entries.length < state.total) {
      grid.append(sentinel)
      observer.observe(sentinel)
    }
  }

  async function loadMore() {
    const drawn = version
    const before = state.entries.length
    await gallery.more()
    if (drawn === version) fill(before)
  }

  // what the listing says goes on the page
  function render() {
    $('[data-banner]').hidden = state.unlocked
    $('[data-up]').disabled = state.parent === null
    $('[data-crumbs]').replaceChildren(...trail(state.path).map(({ name, path }) => {
      const button = document.createElement('button')
      button.type = 'button'
      button.textContent = name
      button.onclick = () => go(path)
      return button
    }))
    $('[data-sort]').value = state.sort
    message(state.entries.length ? '' : 'Nothing here.')
    observer.disconnect()
    grid.replaceChildren()
    fill(0)
  }

  // asks the gallery something that gives a new listing, and draws it unless another was asked for meanwhile
  async function reload(action) {
    const asked = ++version
    try {
      await action()
    } catch (error) {
      if (asked === version) message(error.message)
      return
    }
    if (asked === version) render()
  }

  function go(path) {
    // the tiles of the folder that is left go at once
    version++
    observer.disconnect()
    grid.replaceChildren()
    return reload(() => gallery.open(path))
  }

  // lets go of the picture, and stops what plays
  function emptyStage() {
    $('[data-viewer-image]').removeAttribute('src')
    player.removeAttribute('src')
    player.load()
  }

  function closeView() {
    viewing = null
    $('[data-viewer]').hidden = true
    emptyStage()
  }

  async function view(entry) {
    viewing = entry
    $('[data-viewer]').hidden = false
    emptyStage()
    const plays = Boolean(entry.media)
    $('[data-viewer-image]').hidden = plays
    player.hidden = !plays
    $('[data-viewer-name]').textContent = entry.label ?? entry.name
    $('[data-viewer-note]').textContent = 'Loading…'
    const url = await gallery.picture(entry)
    if (viewing !== entry) return
    $('[data-viewer-note]').textContent = url ? '' : 'This file could not be opened.'
    if (url) (plays ? player : $('[data-viewer-image]')).src = url
  }

  const viewable = () => state.entries.filter((entry) => VIEWABLE.includes(tileKind(entry, state.unlocked)))

  // what goes wrong with a file is told where it is looked at
  const tell = (text) => { $(viewing ? '[data-viewer-note]' : '[data-message]').textContent = text }

  async function openWorkflow(entry) {
    tell('')
    let file
    try {
      const { workflow, prompt } = await gallery.workflow(entry)
      file = new File([workflow ?? prompt], `${(entry.label ?? entry.name).replace(/\.[^.]+$/, '')}.json`, { type: 'application/json' })
    } catch (error) {
      return tell(error.message)
    }
    // the gallery is modal, so the new tab would open behind it
    dialog.close()
    await app.handleFile(file)
  }

  async function remove(entry) {
    if (!(await ask(`Delete ${entry.label ?? entry.name}? It cannot be brought back.`, 'Delete', false))) return
    const list = viewable()
    const at = list.indexOf(entry)
    try {
      await gallery.remove(entry)
    } catch (error) {
      return tell(error.message)
    }
    const tile = [...grid.children].find((child) => child.entry === entry)
    if (tile) observer.unobserve(tile)
    tile?.remove()
    message(state.total ? '' : 'Nothing here.')
    if (viewing !== entry) return
    const next = list[at + 1] ?? list[at - 1]
    if (next) view(next)
    else closeView()
  }

  async function step(delta) {
    let list = viewable()
    const at = list.indexOf(viewing) + delta
    if (at >= list.length) {
      await loadMore()
      list = viewable()
    }
    if (at >= 0 && at < list.length) view(list[at])
  }

  $('[data-close]').onclick = () => dialog.close()
  $('[data-up]').onclick = () => go(state.parent)
  $('[data-sort]').onchange = (event) => reload(() => gallery.setSort(event.target.value))
  $('[data-search]').oninput = (event) => {
    clearTimeout(typing)
    typing = setTimeout(() => reload(() => gallery.search(event.target.value)), 300)
  }
  $('[data-unlock]').onclick = () => unlockKey()
  $('[data-viewer-close]').onclick = closeView
  $('[data-viewer-workflow]').onclick = () => openWorkflow(viewing)
  $('[data-viewer-delete]').onclick = () => remove(viewing)
  $('[data-previous]').onclick = () => step(-1)
  $('[data-next]').onclick = () => step(1)
  player.onerror = () => tell('This browser cannot play this file.')
  dialog.addEventListener('keydown', (event) => {
    // on the player the arrows move through what plays
    if (!viewing || event.target === player || !['ArrowLeft', 'ArrowRight'].includes(event.key)) return
    step(event.key === 'ArrowLeft' ? -1 : 1)
  })
  // Escape puts the large view away before it closes the gallery
  dialog.addEventListener('cancel', (event) => {
    if (!viewing) return
    event.preventDefault()
    closeView()
  })
  dialog.addEventListener('close', () => {
    clearTimeout(typing)
    observer.disconnect()
    gallery.drop()
    relock = null
    dialog.remove()
  })

  // when the key locks or unlocks, what is held from it goes at once, and the folder is listed again
  relock = (keys) => {
    closeView()
    gallery.drop()
    $('[data-banner]').hidden = keys.unlocked
    return go(state.path)
  }

  document.body.append(dialog)
  dialog.showModal()
  return go('')
}

watchLock((keys) => relock?.(keys))

// there is nothing to see until the key is unlocked, which popup.js marks on the page
const GALLERY_BUTTON_STYLE = `
  <style>
    html:not(.suaveplan-unlocked) .suaveplan-gallery-button { display: none }
  </style>`

app.registerExtension({
  name: 'suaveplan.gallery',
  actionBarButtons: [{ icon: 'pi pi-images', tooltip: 'SuavePlan gallery', class: 'suaveplan-gallery-button', onClick: openGallery }],

  setup() {
    document.head.insertAdjacentHTML('beforeend', GALLERY_BUTTON_STYLE)
  }
})
