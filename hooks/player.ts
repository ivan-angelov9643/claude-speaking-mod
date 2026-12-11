import { atom, update } from 'claude-code'
import type { EngineInterface } from 'claude-code'
import { INITIAL } from './state'

const phase = atom({ plugin: 'tts-reader', key: 'phase' } as const, INITIAL.phase)

// The Python player (tts_read.py) and the files in ~/.claude it shares with the mod.

let home = ''
// the user's ~/.claude folder, where the player keeps its files
async function dir($: EngineInterface) {
  if (!home) home = ((await $.env.get('USERPROFILE')) ?? '').replace(/\\/g, '/') + '/.claude'
  return home
}

let py = ''
// the first working Python: a per-user install, else PATH (the desktop app's PATH may only hold the Store stub)
async function python($: EngineInterface) {
  if (py) return py
  const base = ((await $.env.get('LOCALAPPDATA')) ?? '').replace(/\\/g, '/')
  const found = base ? [15, 14, 13, 12, 11, 10, 9].map(v => `${base}/Programs/Python/Python3${v}/python.exe`) : []
  for (const exe of [...found, 'python']) {
    try {
      if ((await $.process.run([exe, '-c', 'pass'], { timeoutMs: 5000 })).exitCode === 0) return (py = exe)
    } catch {}
  }
  return 'python'
}

// Runs one tts_read.py mode: play, prep, stop or log.
export async function runPlayer($: EngineInterface, args: string[], stdin?: string) {
  const cmd = [await python($), $.plugin.root + '/tts_read.py', ...args]
  return $.process.run(cmd, { ...(stdin === undefined ? {} : { stdin }), timeoutMs: 60000 })
}

let lastPhase = ''
// What the player is doing: "render" (preparing audio), "play", "pause" or "" (idle).
export async function playerPhase($: EngineInterface): Promise<string> {
  try {
    return (lastPhase = (await $.fs.read((await dir($)) + '/tts_state')).trim())
  } catch {
    return lastPhase // a read that failed while the player renamed the file is not "idle"
  }
}

export type At = { pos: number; len: number }
let lastAt: At | null = null
// Where the player is in the text being spoken, in x1 ms; null when nothing plays.
export async function position($: EngineInterface, isActive: boolean): Promise<At | null> {
  if (!isActive) return (lastAt = null)
  let raw = ''
  try {
    raw = (await $.fs.read((await dir($)) + '/tts_pos')).trim()
  } catch {
    return lastAt // read while the player renamed the file: keep the last
  }
  const [pos, len] = raw.split(',').map(Number)
  if (!len || pos === undefined || Number.isNaN(pos)) return lastAt // read while the player wrote it: keep the last
  return (lastAt = { pos, len })
}

// A button press while speaking (pause, back, fwd, seek <ms>, speed <x1000>): the player takes it within 0.1 s.
export async function transport($: EngineInterface, cmd: string) {
  const now = await playerPhase($)
  if (now !== 'play' && now !== 'pause') return
  await $.fs.write((await dir($)) + '/tts_cmd', cmd)
  if (cmd === 'pause') await update($, phase, () => (now === 'play' ? 'pause' : 'play'))
}

// The text selected with the mouse (double-click a word, triple-click a line, or drag) as of the last look.
let lastSelection = ''
let seenSelection = ''
async function selectedText($: EngineInterface): Promise<string> {
  try {
    return ((await $.ui.selection())?.text ?? '').trim()
  } catch {
    return ''
  }
}

// A selection made before this reply is not a request to jump.
export async function ignoreSelection($: EngineInterface) {
  lastSelection = seenSelection = await selectedText($)
}

// While speaking, a new selection makes the player jump to the sentence that holds it.
export async function followSelection($: EngineInterface) {
  const text = await selectedText($)
  // a drag changes the text at every look: act once it is the same twice, which is when the button is let go
  if (text !== seenSelection) {
    seenSelection = text
    return
  }
  if (text === lastSelection) return
  lastSelection = text
  if (!text) return
  await $.fs.write((await dir($)) + '/tts_sel', text)
  await $.fs.write((await dir($)) + '/tts_cmd', 'jump')
}
