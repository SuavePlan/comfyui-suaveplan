import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createGallery, sealedAndShown, tileKind, trail } from '../../web/gallery_model.js'

const entry = (name, more = {}) => ({ name, label: null, kind: 'file', size: 1, mtime: 1, sealed: false, key: null, picture: true, ...more })
const page = (names, more = {}) => ({ path: '', parent: null, unlocked: true, total: names.length, entries: names.map((name) => entry(name)), ...more })
const deferred = () => {
  let resolve
  const promise = new Promise((done) => { resolve = done })
  return { promise, resolve }
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 0))

// a gallery over stand-ins for the server and for the page's object URLs
function harness({ json = async () => page([]), blob = async (url) => `blob of ${url}`, concurrency } = {}) {
  const log = { json: [], blobs: [], revoked: [] }
  let made = 0
  const gallery = createGallery({
    getJson: (url, options) => { log.json.push(options ? `${options.method} ${url}` : url); return json(url, options) },
    getBlob: (url) => { log.blobs.push(url); return blob(url) },
    makeUrl: () => `object:${made++}`,
    revokeUrl: (url) => log.revoked.push(url),
    concurrency
  })
  return { gallery, log }
}

test('opens a folder by asking for its first page', async () => {
  const { gallery, log } = harness({ json: async () => page(['a.png', 'b.png'], { path: '2026-12-06/shots', parent: '2026-12-06' }) })

  await gallery.open('2026-12-06/shots')

  assert.deepEqual(log.json, ['/suaveplan/gallery?path=2026-12-06%2Fshots&sort=date&q=&offset=0&limit=100'])
  assert.deepEqual(gallery.state, { path: '2026-12-06/shots', parent: '2026-12-06', entries: [entry('a.png'), entry('b.png')], total: 2,
    unlocked: true, sort: 'date', query: '' })
})

test('asks for the next page until every entry is held, once at a time', async () => {
  const answers = [page(['a.png', 'b.png'], { total: 4 }), page(['c.png', 'd.png'], { total: 4 })]
  const { gallery, log } = harness({ json: async () => answers.shift() })
  await gallery.open('')

  await Promise.all([gallery.more(), gallery.more()])
  await gallery.more()

  assert.equal(log.json.length, 2)
  assert.match(log.json[1], /&offset=2&limit=100$/)
  assert.deepEqual(gallery.state.entries.map((held) => held.name), ['a.png', 'b.png', 'c.png', 'd.png'])
})

test('sorting and searching ask again from the start, and keep what they were given', async () => {
  const { gallery, log } = harness({ json: async () => page(['a.png']) })
  await gallery.open('sub')

  await gallery.setSort('name')
  await gallery.search('cat & dog')

  assert.deepEqual(log.json.slice(1), ['/suaveplan/gallery?path=sub&sort=name&q=&offset=0&limit=100',
    '/suaveplan/gallery?path=sub&sort=name&q=cat+%26+dog&offset=0&limit=100'])
  assert.deepEqual([gallery.state.sort, gallery.state.query], ['name', 'cat & dog'])
})

test('ignores the answer for a folder that was left meanwhile', async () => {
  const slow = deferred()
  const { gallery } = harness({ json: (url) => (url.includes('path=slow') ? slow.promise : Promise.resolve(page(['b.png']))) })
  const first = gallery.open('slow')

  await gallery.open('quick')
  slow.resolve(page(['a.png']))
  await first

  assert.deepEqual([gallery.state.path, gallery.state.entries.map((held) => held.name)], ['quick', ['b.png']])
})

test('fetches a thumbnail once per entry and gives the same address again', async () => {
  const { gallery, log } = harness({ json: async () => page(['a.png']) })
  await gallery.open('sub')
  const [a] = gallery.state.entries

  const [first, again] = await Promise.all([gallery.thumb(a), gallery.thumb(a)])

  assert.deepEqual([first, again, await gallery.thumb(a)], ['object:0', 'object:0', 'object:0'])
  assert.deepEqual(log.blobs, ['/suaveplan/gallery/thumb?path=sub%2Fa.png'])
})

test('never has more than its share of requests going at once', async () => {
  const waiting = []
  const { gallery, log } = harness({ concurrency: 2, blob: () => new Promise((resolve) => waiting.push(resolve)),
    json: async () => page(['1', '2', '3', '4', '5']) })
  await gallery.open('')

  const urls = gallery.state.entries.map((held) => gallery.thumb(held))
  await settle()
  assert.equal(log.blobs.length, 2)
  waiting.shift()('blob')
  await settle()
  assert.equal(log.blobs.length, 3)
  while (waiting.length) {
    waiting.shift()('blob')
    await settle()
  }

  assert.deepEqual(await Promise.all(urls), ['object:0', 'object:1', 'object:2', 'object:3', 'object:4'])
  assert.equal(log.blobs.length, 5)
})

test('asks for no thumbnail of what has none, of a sealed file while locked, or of one sealed to another key', async () => {
  const entries = [entry('clip.mp4', { picture: false }), entry('x', { kind: 'folder', picture: false }), entry('a', { sealed: true }),
    entry('b', { sealed: true, key: 'other', picture: false }), entry('c', { sealed: true, key: 'mine' })]
  const { gallery, log } = harness({ json: async () => ({ ...page([]), unlocked: false, total: 5, entries }) })
  await gallery.open('')

  const locked = await Promise.all(gallery.state.entries.map((held) => gallery.thumb(held)))
  gallery.state.unlocked = true
  const unlocked = await Promise.all(gallery.state.entries.map((held) => gallery.thumb(held)))

  assert.deepEqual(locked, [null, null, null, null, null])
  assert.deepEqual(unlocked, [null, null, 'object:0', null, 'object:1'])
  assert.deepEqual(log.blobs, ['/suaveplan/gallery/thumb?path=a', '/suaveplan/gallery/thumb?path=c'])
})

test('asks for the thumbnail of a video as of a picture, and for none of a sound', async () => {
  const entries = [entry('clip.mp4', { picture: false, media: 'video' }), entry('tone.wav', { picture: false, media: 'audio' }),
    entry('a', { picture: false, media: 'video', sealed: true, key: 'mine' })]
  const { gallery, log } = harness({ json: async () => ({ ...page([]), unlocked: false, total: 3, entries }) })
  await gallery.open('')

  const locked = await Promise.all(gallery.state.entries.map((held) => gallery.thumb(held)))
  gallery.state.unlocked = true
  const unlocked = await Promise.all(gallery.state.entries.map((held) => gallery.thumb(held)))

  assert.deepEqual(locked, ['object:0', null, null])
  assert.deepEqual(unlocked, ['object:0', null, 'object:1'])
  assert.deepEqual(log.blobs, ['/suaveplan/gallery/thumb?path=clip.mp4', '/suaveplan/gallery/thumb?path=a'])
})

test('says nothing for a thumbnail the server refused', async () => {
  const { gallery } = harness({ json: async () => page(['a.png']), blob: async () => null })
  await gallery.open('')

  assert.equal(await gallery.thumb(gallery.state.entries[0]), null)
})

test('moving to another folder revokes the thumbnails and pictures of the old one', async () => {
  const { gallery, log } = harness({ json: async () => page(['a.png', 'b.png']) })
  await gallery.open('one')
  const [a, b] = gallery.state.entries
  await gallery.thumb(a)
  await gallery.thumb(b)
  await gallery.picture(a)

  await gallery.open('two')

  assert.deepEqual(log.revoked, ['object:0', 'object:1', 'object:2'])
  assert.equal(await gallery.thumb(gallery.state.entries[0]), 'object:3')
})

test('makes no address for what comes in after its folder was left', async () => {
  const slow = deferred()
  const { gallery, log } = harness({ json: async () => page(['a.png']), blob: () => slow.promise })
  await gallery.open('one')
  const url = gallery.thumb(gallery.state.entries[0])
  await settle()

  await gallery.open('two')
  slow.resolve('late')

  assert.equal(await url, null)
  assert.deepEqual(log.revoked, [])
})

test('keeps only the last few pictures', async () => {
  const names = ['1', '2', '3', '4', '5', '6', '7']
  const { gallery, log } = harness({ json: async () => page(names) })
  await gallery.open('')

  for (const held of gallery.state.entries) await gallery.picture(held)

  assert.deepEqual(log.blobs.map((url) => url.replace(/.*path=/, '')), names)
  assert.deepEqual(log.revoked, ['object:0', 'object:1'])
  assert.equal(await gallery.picture(gallery.state.entries[6]), 'object:6')
  assert.equal(log.blobs.length, 7)
})

const played = (name, media) => entry(name, { picture: false, media })

test('holds one video or sound at a time, apart from the pictures', async () => {
  const entries = [entry('a.png'), played('one.mp4', 'video'), played('two.wav', 'audio')]
  const { gallery, log } = harness({ json: async () => ({ ...page([]), total: 3, entries }) })
  await gallery.open('')

  for (const held of entries) await gallery.picture(held)

  assert.deepEqual(log.revoked, ['object:1'])
  assert.equal(await gallery.picture(entries[0]), 'object:0')
})

test('lets go of what it plays when that is deleted or all is dropped', async () => {
  const entries = [played('one.mp4', 'video'), played('two.mp4', 'video')]
  const { gallery, log } = harness({ json: async (url, options) => (options ? {} : { ...page([]), total: 2, entries }) })
  await gallery.open('')

  await gallery.picture(entries[0])
  await gallery.remove(entries[0])
  assert.deepEqual(log.revoked, ['object:0'])

  await gallery.picture(entries[1])
  gallery.drop()
  assert.deepEqual(log.revoked, ['object:0', 'object:1'])
})

test('tells video and sound from other files, and marks the sealed ones as it does pictures', () => {
  const tiles = [played('a', 'video'), played('b', 'audio'), played('c', null), { ...played('d', 'video'), sealed: true, key: 'mine' }]

  assert.deepEqual(tiles.map((tile) => tileKind(tile, true)), ['video', 'audio', 'file', 'video'])
  assert.deepEqual(tiles.map((tile) => tileKind(tile, false)), ['video', 'audio', 'file', 'locked'])
  assert.deepEqual(tiles.map((tile) => sealedAndShown(tile, true)), [false, false, false, true])
})

test('dropping revokes every thumbnail and picture and forgets the entries', async () => {
  const { gallery, log } = harness({ json: async () => page(['a.png', 'b.png']) })
  await gallery.open('sub')
  await gallery.thumb(gallery.state.entries[0])
  await gallery.picture(gallery.state.entries[1])

  gallery.drop()

  assert.deepEqual(log.revoked, ['object:0', 'object:1'])
  assert.deepEqual(gallery.state, { path: 'sub', parent: null, entries: [], total: 0, unlocked: false, sort: 'date', query: '' })
})

test('a listing that comes in after a drop is not shown', async () => {
  const late = deferred()
  const { gallery } = harness({ json: () => late.promise })
  const opened = gallery.open('sub')

  gallery.drop()
  late.resolve(page(['castle at dusk.png']))
  await opened

  assert.deepEqual(gallery.state.entries, [])
})

test('asks for the workflow inside a picture by its path', async () => {
  const found = { workflow: '{"id": 7}', prompt: null }
  const { gallery, log } = harness({ json: async (url) => (url.includes('/workflow?') ? found : page(['a.png'])) })
  await gallery.open('sub')

  assert.equal(await gallery.workflow(gallery.state.entries[0]), found)
  assert.equal(log.json[1], '/suaveplan/gallery/workflow?path=sub%2Fa.png')
})

test('deleting a picture asks the server, then drops it with the thumbnail and the picture held of it', async () => {
  const { gallery, log } = harness({ json: async (url, options) => (options ? {} : page(['a.png', 'b.png', 'c.png'])) })
  await gallery.open('sub')
  const [a, b] = gallery.state.entries
  await gallery.thumb(a)
  await gallery.thumb(b)
  await gallery.picture(a)

  await gallery.remove(a)

  assert.equal(log.json[1], 'DELETE /suaveplan/gallery?path=sub%2Fa.png')
  assert.deepEqual(log.revoked, ['object:0', 'object:2'])
  assert.deepEqual([gallery.state.entries.map((held) => held.name), gallery.state.total], [['b.png', 'c.png'], 2])
  assert.equal(await gallery.thumb(b), 'object:1')
})

test('a picture the server would not delete stays with everything held of it', async () => {
  const { gallery, log } = harness({ json: async (url, options) => { if (options) throw new Error('Not found.'); return page(['a.png']) } })
  await gallery.open('')
  const [a] = gallery.state.entries
  await gallery.thumb(a)

  await assert.rejects(gallery.remove(a), { message: 'Not found.' })

  assert.deepEqual(log.revoked, [])
  assert.deepEqual([gallery.state.entries, gallery.state.total], [[a], 1])
})

test('a page asked for before a deletion is not used, and is asked for again from where the entries now end', async () => {
  const late = deferred()
  const answers = [page(['a.png', 'b.png'], { total: 4 }), late.promise, page(['c.png', 'd.png'], { total: 3 })]
  const { gallery, log } = harness({ json: async (url, options) => (options ? {} : answers.shift()) })
  await gallery.open('')
  const [a] = gallery.state.entries

  const more = gallery.more()
  await gallery.remove(a)
  late.resolve(page(['c.png', 'd.png'], { total: 4 }))
  await more

  assert.deepEqual([gallery.state.entries.map((held) => held.name), gallery.state.total], [['b.png'], 3])
  await gallery.more()
  assert.match(log.json[3], /&offset=1&limit=100$/)
  assert.deepEqual(gallery.state.entries.map((held) => held.name), ['b.png', 'c.png', 'd.png'])
})

test('deleting what the gallery no longer lists changes nothing in it', async () => {
  const { gallery, log } = harness({ json: async (url, options) => (options ? {} : page(['a.png'])) })
  await gallery.open('one')
  const [a] = gallery.state.entries
  const left = gallery.remove(a)

  await gallery.open('two')
  await left

  assert.deepEqual([gallery.state.path, gallery.state.entries.map((held) => held.name), gallery.state.total], ['two', ['a.png'], 1])
})

test('tells what a tile shows', () => {
  const sealed = (more) => entry('x', { sealed: true, ...more })
  const tiles = [entry('d', { kind: 'folder', picture: false }), entry('a'), entry('b', { picture: false }), sealed({ key: 'mine' }),
    sealed({ key: 'old' }), sealed({ key: 'other', picture: false }), sealed({ key: null, picture: false })]

  assert.deepEqual(tiles.map((tile) => tileKind(tile, true)), ['folder', 'picture', 'file', 'picture', 'picture', 'other', 'unreadable'])
  assert.deepEqual(tiles.map((tile) => tileKind(tile, false)), ['folder', 'picture', 'file', 'locked', 'locked', 'locked', 'locked'])
})

test('marks the sealed files that are shown, not the lock tiles that stand for the others', () => {
  const sealed = (more) => entry('x', { sealed: true, ...more })
  const tiles = [entry('a'), entry('d', { kind: 'folder', picture: false }), sealed({ key: 'mine' }), sealed({ key: 'old', picture: false }),
    sealed({ key: 'other' }), sealed({ key: null })]

  assert.deepEqual(tiles.map((tile) => sealedAndShown(tile, true)), [false, false, true, true, false, false])
  assert.deepEqual(tiles.map((tile) => sealedAndShown(tile, false)), [false, false, false, false, false, false])
})

test('breaks a folder path into the folders to click', () => {
  assert.deepEqual(trail(''), [{ name: 'Output', path: '' }])
  assert.deepEqual(trail('2026-12-06/shots'), [{ name: 'Output', path: '' }, { name: '2026-12-06', path: '2026-12-06' },
    { name: 'shots', path: '2026-12-06/shots' }])
})
