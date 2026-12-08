// What the gallery holds and asks the server for: nothing here touches the page. The page gives it the means to fetch
// (getJson, getBlob) and to make and revoke object URLs, and draws from `state`.

const PAGE = 100
// full size pictures are large, so only the last few are kept
const PICTURES_KEPT = 5

// the tiles that open large
export const VIEWABLE = ['picture', 'video', 'audio']

// what a tile shows for an entry: a folder, a lock (the key is locked, another one sealed it, or it cannot be read), a
// picture, video, audio, or any other file
export function tileKind(entry, unlocked) {
  if (entry.kind === 'folder') return 'folder'
  if (entry.sealed && !unlocked) return 'locked'
  if (entry.sealed && entry.key === 'other') return 'other'
  if (entry.sealed && entry.key === null) return 'unreadable'
  return entry.picture ? 'picture' : (entry.media ?? 'file')
}

// whether a tile carries a lock mark: what is sealed and shown. The lock tiles stand for the sealed files that are not.
export function sealedAndShown(entry, unlocked) {
  return entry.sealed && [...VIEWABLE, 'file'].includes(tileKind(entry, unlocked))
}

// a folder path of the output folder as the folders leading to it, each with the path to go there
export function trail(path) {
  const folders = path ? path.split('/') : []
  return [{ name: 'Output', path: '' }, ...folders.map((name, i) => ({ name, path: folders.slice(0, i + 1).join('/') }))]
}

export function createGallery({ getJson, getBlob, makeUrl, revokeUrl, concurrency = 4 }) {
  const state = { path: '', parent: null, entries: [], total: 0, unlocked: false, sort: 'date', query: '' }
  // file path -> { url, promise } for what is fetched or on its way
  const thumbs = new Map()
  const pictures = new Map()
  // a video can be very large, so only the one being played is kept
  const playing = new Map()
  const waiting = []
  let running = 0
  // changes whenever a listing on its way stops being wanted
  let listed = 0
  let loading = null

  const filePath = (entry) => (state.path ? `${state.path}/${entry.name}` : entry.name)

  async function load(offset) {
    const asked = listed
    const answer = await getJson(`/suaveplan/gallery?${new URLSearchParams({ path: state.path, sort: state.sort, q: state.query, offset, limit: PAGE })}`)
    if (asked !== listed) return
    Object.assign(state, { parent: answer.parent, total: answer.total, unlocked: answer.unlocked })
    state.entries = offset ? [...state.entries, ...answer.entries] : answer.entries
  }

  function letGo(held, path) {
    const url = held.get(path)?.url
    if (url) revokeUrl(url)
    held.delete(path)
  }

  function release(held) {
    for (const { url } of held.values()) if (url) revokeUrl(url)
    held.clear()
  }

  function forget() {
    release(thumbs)
    release(pictures)
    release(playing)
    listed++
  }

  function next() {
    while (running < concurrency && waiting.length) {
      const { job, resolve, reject } = waiting.shift()
      running++
      job().then(resolve, reject).finally(() => {
        running--
        next()
      })
    }
  }

  function fetchUrl(held, route, entry, kept = Infinity) {
    const path = filePath(entry)
    if (held.has(path)) return held.get(path).promise
    const item = { url: null }
    held.set(path, item)
    item.promise = new Promise((resolve, reject) => {
      waiting.push({
        resolve,
        reject,
        async job() {
          // let go of, or pushed out, while it waited or was on its way
          if (held.get(path) !== item) return null
          const blob = await getBlob(`/suaveplan/gallery/${route}?${new URLSearchParams({ path })}`)
          if (!blob || held.get(path) !== item) return null
          item.url = makeUrl(blob)
          return item.url
        }
      })
      next()
    })
    if (held.size > kept) letGo(held, held.keys().next().value)
    return item.promise
  }

  return {
    state,

    open(path) {
      forget()
      Object.assign(state, { path, parent: null, entries: [], total: 0 })
      return load(0)
    },

    setSort(sort) {
      state.sort = sort
      listed++
      return load(0)
    },

    search(query) {
      state.query = query
      listed++
      return load(0)
    },

    // the next page, if there is one; asked twice at once it is asked for once
    async more() {
      if (state.entries.length >= state.total) return
      loading ??= load(state.entries.length).finally(() => { loading = null })
      await loading
    },

    // an object URL for the entry's thumbnail, or null when it has none to show
    async thumb(entry) {
      if (!(entry.picture || entry.media === 'video') || (entry.sealed && !state.unlocked)) return null
      return fetchUrl(thumbs, 'thumb', entry)
    },

    // an object URL for the whole file: the picture, video or sound
    async picture(entry) {
      return entry.media ? fetchUrl(playing, 'picture', entry, 1) : fetchUrl(pictures, 'picture', entry, PICTURES_KEPT)
    },

    // the workflow and the prompt a file was saved with, as { workflow, prompt }, either of them null
    workflow(entry) {
      return getJson(`/suaveplan/gallery/workflow?${new URLSearchParams({ path: filePath(entry) })}`)
    },

    // deletes the file on the server, and then lets go of all that is held of it
    async remove(entry) {
      const path = filePath(entry)
      await getJson(`/suaveplan/gallery?${new URLSearchParams({ path })}`, { method: 'DELETE' })
      letGo(thumbs, path)
      letGo(pictures, path)
      letGo(playing, path)
      if (!state.entries.includes(entry)) return
      state.entries = state.entries.filter((held) => held !== entry)
      state.total--
      // a page on its way was asked for where the entries ended before
      listed++
    },

    // every address, file and name held is let go of, for when the key locks or the gallery is closed
    drop() {
      forget()
      Object.assign(state, { parent: null, entries: [], total: 0, unlocked: false })
    }
  }
}
