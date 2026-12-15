// What the key popup says, as plain functions of what the server answered: nothing here touches the page

export const LOCK_CHOICES = {
  5: 'after 5 minutes',
  15: 'after 15 minutes',
  30: 'after 30 minutes',
  60: 'after 60 minutes',
  120: 'after 120 minutes',
  180: 'after 180 minutes',
  tabs: 'when all tabs close',
  restart: 'when ComfyUI restarts'
}

const files = (count) => `${count} ${count === 1 ? 'file' : 'files'}`

export const statusLine = (state) => (state.keys ? (state.unlocked ? 'Unlocked' : 'Locked') : 'No keys')

export const keyLine = (state) => `Private key: ${state.keys ? `stored, ${state.unlocked ? 'unlocked' : 'locked'}` : 'none'}`

export const encryptsLine = (state) => `Save Image encrypts: ${state.encryption ? 'on' : 'off'}`

// folders are browsed, decrypted and upgraded only while the key is open
export const folderEnabled = (state) => state.unlocked
// the public key does the encrypting, so that much of the folder form needs no unlocking
export const canEncrypt = (state) => state.unlocked || state.encryption
export const folderNote = (state) => state.encryption
  ? 'Locked: you can still encrypt. Unlock to decrypt, upgrade or browse.'
  : 'Unlock to use folders.'

// with no private key the keys are what is needed first
export const keysOpen = (state) => !state.keys

export function formatSize(bytes) {
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let value = bytes
  let unit = 0
  while (Math.round(value * 10) / 10 >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit++
  }
  return unit ? `${value.toFixed(1)} ${units[unit]}` : `${value} B`
}

// the question asked before a folder job, with its count: `found` is what the server counted in the folder
export function confirmation({ action, folder, found, hideNames, limitMb }) {
  const encrypt = action === 'encrypt'
  const types = Object.entries(found.extensions)
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([type, count]) => `${type} ${count}`)
    .join(', ')
  const detail = { encrypt: types && `: ${types}`, upgrade: ' to the current format' }[action] ?? ''
  const parts = [`${action[0].toUpperCase()}${action.slice(1)} ${files(found.count)} (${formatSize(found.bytes)}) in ${folder}${detail}.`]
  if (encrypt && found.over_limit) parts.push(`${files(found.over_limit)} over ${limitMb} MB will be skipped.`)
  if (action === 'decrypt' && found.other_key) parts.push(`${found.other_key} sealed with another key will be skipped.`)
  if (action !== 'decrypt' && hideNames) parts.push('File names will be hidden.')
  if (action === 'decrypt') parts.push('Type your password to go ahead.')
  return parts.join(' ')
}

// what a count of nothing says, with what was left out
export function nothingToChange({ action, found, limitMb }) {
  const parts = [`Nothing to ${action} in ${found.folder}.`]
  if (found.over_limit) parts.push(`${found.over_limit} over ${limitMb} MB left out.`)
  if (action === 'decrypt' && found.other_key) parts.push(`${found.other_key} sealed with another key left out.`)
  return parts.join(' ')
}

// a path as the folders leading to it, each with the path to go there: Windows (drive or share) or POSIX
export function crumbs(path) {
  const root = /^(?:[A-Za-z]:|\\\\[^\\]+\\[^\\]+)/.exec(path)?.[0]
  const separator = root ? '\\' : '/'
  let current = root ? root + separator : separator
  const found = [{ name: root ?? '/', path: current }]
  for (const name of path.slice(root?.length ?? 1).split(/[\\/]/).filter(Boolean)) {
    current += (current.endsWith(separator) ? '' : separator) + name
    found.push({ name, path: current })
  }
  return found
}

export function jobSummary(job) {
  const some = (list) => `${files(list.length)}, for example ${list.slice(0, 3).join('; ')}.`
  const parts = [job.cancelled
    ? `Stopped after ${job.done} of ${job.total}.`
    : `${files(job.done - job.failed.length)} ${job.action.replace(/e?$/, 'ed')}.`]
  if (job.failed.length) parts.push(`Not changed: ${some(job.failed)}`)
  if (job.skipped.length) parts.push(`Skipped: ${some(job.skipped)}`)
  return parts.join(' ')
}
