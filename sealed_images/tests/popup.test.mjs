import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  LOCK_CHOICES, canEncrypt, confirmation, crumbs, encryptsLine, folderEnabled, folderNote, formatSize, jobSummary, keyLine,
  keysOpen, nothingToChange, statusLine
} from '../../web/popup_model.js'

const NO_KEYS = { keys: false, unlocked: false, encryption: false }
const LOCKED = { keys: true, unlocked: false, encryption: true }
const UNLOCKED = { keys: true, unlocked: true, encryption: true }

test('says where the keys stand', () => {
  assert.deepEqual([NO_KEYS, LOCKED, UNLOCKED].map(statusLine), ['No keys', 'Locked', 'Unlocked'])
  assert.deepEqual([NO_KEYS, LOCKED, UNLOCKED].map(keyLine),
    ['Private key: none', 'Private key: stored, locked', 'Private key: stored, unlocked'])
  assert.deepEqual([NO_KEYS, LOCKED].map(encryptsLine), ['Save Image encrypts: off', 'Save Image encrypts: on'])
})

test('opens the folder only while unlocked, and the keys when there are none', () => {
  assert.deepEqual([NO_KEYS, LOCKED, UNLOCKED].map(folderEnabled), [false, false, true])
  assert.deepEqual([NO_KEYS, LOCKED, UNLOCKED].map(keysOpen), [true, false, false])
})

test('lets a folder be encrypted with only the public key, and says what still needs unlocking', () => {
  assert.deepEqual([NO_KEYS, LOCKED, UNLOCKED].map(canEncrypt), [false, true, true])
  assert.equal(folderNote(LOCKED), 'Locked: you can still encrypt. Unlock to decrypt, upgrade or browse.')
  assert.equal(folderNote(NO_KEYS), 'Unlock to use folders.')
})

test('offers the lock times in words, shortest first', () => {
  assert.deepEqual(Object.keys(LOCK_CHOICES), ['5', '15', '30', '60', '120', '180', 'tabs', 'restart'])
  assert.equal(LOCK_CHOICES[15], 'after 15 minutes')
  assert.equal(LOCK_CHOICES.tabs, 'when all tabs close')
  assert.equal(LOCK_CHOICES.restart, 'when ComfyUI restarts')
})

test('sizes are 1024 based with one decimal', () => {
  assert.deepEqual([0, 1023, 1536, 1048575, 3.2 * 1024 ** 3].map(formatSize), ['0 B', '1023 B', '1.5 KB', '1.0 MB', '3.2 GB'])
})

const FOUND = { count: 214, bytes: 3.2 * 1024 ** 3, extensions: { mp4: 4, png: 180, webp: 30 }, over_limit: 2 }

test('an encrypt says how much, where, what is left out and what happens to the names', () => {
  assert.equal(confirmation({ action: 'encrypt', folder: 'D:\\Pics', found: FOUND, hideNames: true, limitMb: 500 }),
    'Encrypt 214 files (3.2 GB) in D:\\Pics: png 180, webp 30, mp4 4. 2 files over 500 MB will be skipped. ' +
    'File names will be hidden.')
})

test('an encrypt leaves out what does not apply', () => {
  const found = { count: 1, bytes: 1536, extensions: { png: 1 }, over_limit: 0 }
  assert.equal(confirmation({ action: 'encrypt', folder: 'D:\\Pics', found, hideNames: false, limitMb: 500 }),
    'Encrypt 1 file (1.5 KB) in D:\\Pics: png 1.')
  assert.match(confirmation({ action: 'encrypt', folder: 'x', found: { ...found, over_limit: 1 }, hideNames: false, limitMb: 5 }),
    /1 file over 5 MB will be skipped\./)
})

test('a decrypt names the folder, has no types, and says what another key leaves', () => {
  const found = { count: 40, bytes: 2 * 1024 ** 2, extensions: { png: 40 }, over_limit: 0, other_key: 12 }
  assert.equal(confirmation({ action: 'decrypt', folder: '/home/me/pics', found, hideNames: true, limitMb: 500 }),
    'Decrypt 40 files (2.0 MB) in /home/me/pics. 12 sealed with another key will be skipped. Type your password to go ahead.')
  assert.doesNotMatch(confirmation({ action: 'decrypt', folder: 'x', found: { ...found, other_key: 0 }, limitMb: 500 }), /another key/)
})

test('an upgrade says it renews the files and what happens to the names, and has nothing to do with another key', () => {
  const found = { count: 3, bytes: 1536, extensions: {}, over_limit: 0, other_key: 2, old_format: 3 }
  assert.equal(confirmation({ action: 'upgrade', folder: 'D:\\Pics', found, hideNames: true, limitMb: 500 }),
    'Upgrade 3 files (1.5 KB) in D:\\Pics to the current format. File names will be hidden.')
  assert.equal(confirmation({ action: 'upgrade', folder: 'D:\\Pics', found, hideNames: false, limitMb: 500 }),
    'Upgrade 3 files (1.5 KB) in D:\\Pics to the current format.')
})

test('says what was left out when there is nothing to change', () => {
  const found = { folder: 'D:\\Pics', over_limit: 2, other_key: 3 }
  assert.equal(nothingToChange({ action: 'encrypt', found: { ...found, other_key: 0 }, limitMb: 500 }),
    'Nothing to encrypt in D:\\Pics. 2 over 500 MB left out.')
  assert.equal(nothingToChange({ action: 'decrypt', found: { ...found, over_limit: 0 }, limitMb: 500 }),
    'Nothing to decrypt in D:\\Pics. 3 sealed with another key left out.')
  assert.equal(nothingToChange({ action: 'upgrade', found: { ...found, over_limit: 0 }, limitMb: 500 }),
    'Nothing to upgrade in D:\\Pics.')
})

test('breaks a path into the folders to click', () => {
  assert.deepEqual(crumbs('D:\\Pics\\x'),
    [{ name: 'D:', path: 'D:\\' }, { name: 'Pics', path: 'D:\\Pics' }, { name: 'x', path: 'D:\\Pics\\x' }])
  assert.deepEqual(crumbs('D:\\'), [{ name: 'D:', path: 'D:\\' }])
  assert.deepEqual(crumbs('/a/b'), [{ name: '/', path: '/' }, { name: 'a', path: '/a' }, { name: 'b', path: '/a/b' }])
  assert.deepEqual(crumbs('/'), [{ name: '/', path: '/' }])
  assert.deepEqual(crumbs('\\\\nas\\pics\\2026'),
    [{ name: '\\\\nas\\pics', path: '\\\\nas\\pics\\' }, { name: '2026', path: '\\\\nas\\pics\\2026' }])
})

test('sums a finished job up', () => {
  const job = { action: 'encrypt', total: 5, done: 5, failed: [], skipped: [], cancelled: false }
  assert.equal(jobSummary(job), '5 files encrypted.')
  assert.equal(jobSummary({ ...job, action: 'decrypt', total: 1, done: 1 }), '1 file decrypted.')
  assert.equal(jobSummary({ ...job, action: 'upgrade' }), '5 files upgraded.')
  assert.equal(jobSummary({ ...job, failed: ['a: no', 'b: no', 'c: no', 'd: no'] }),
    '1 file encrypted. Not changed: 4 files, for example a: no; b: no; c: no.')
  assert.equal(jobSummary({ ...job, skipped: ['big.png: over the size limit'] }),
    '5 files encrypted. Skipped: 1 file, for example big.png: over the size limit.')
})

test('says where a stopped job stopped', () => {
  const job = { action: 'encrypt', total: 214, done: 40, failed: [], skipped: [], cancelled: true }
  assert.equal(jobSummary(job), 'Stopped after 40 of 214.')
  assert.equal(jobSummary({ ...job, failed: ['a'] }), 'Stopped after 40 of 214. Not changed: 1 file, for example a.')
})
