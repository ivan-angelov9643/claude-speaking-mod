import { atom, read, update } from 'claude-code'
import type { EngineInterface } from 'claude-code'
import { followSelection, ignoreSelection, playerPhase, runPlayer, transport } from './player'
import { lastReply, spokenText } from './spoken'
import { INITIAL, SPEEDS } from './state'
import type { Item } from './state'

const current = atom({ plugin: 'tts-reader', key: 'current' } as const, INITIAL.current)
const phase = atom({ plugin: 'tts-reader', key: 'phase' } as const, INITIAL.phase)
const queue = atom({ plugin: 'tts-reader', key: 'queue' } as const, INITIAL.queue)
const speedPick = atom({ plugin: 'tts-reader', key: 'speedPick' } as const, INITIAL.speedPick)
const tick = atom({ plugin: 'tts-reader', key: 'tick' } as const, INITIAL.tick)

// The replies to speak, one at a time, in order.

let pumping = false
let cut = false
let stopping: Promise<void> = Promise.resolve()

// A reply's id, the same for every click on it.
export function idOf(md: string): string {
  let h = 0
  for (let i = 0; i < md.length; i++) h = (h * 31 + md.charCodeAt(i)) | 0
  return 'r' + (h >>> 0).toString(36) + '-' + md.length
}

export async function pickedSpeed($: EngineInterface) {
  return SPEEDS[await read($, speedPick)] ?? '1'
}

// A speed picked while speaking: the player works out how to get there from the speed it started at.
export async function pickSpeed($: EngineInterface, i: number) {
  await update($, speedPick, () => i)
  await transport($, 'speed ' + Math.round(1000 * Number(SPEEDS[i] ?? '1')))
}

// Speaks one reply and resolves once the player is done with it or it was cut.
async function speakOne($: EngineInterface, md: string) {
  try {
    const text = await spokenText($, md)
    if (cut) return
    const res = await runPlayer($, ['play', await pickedSpeed($)], text)
    if (res.exitCode !== 0) $.ui.toast('tts-reader: exit ' + res.exitCode + ' ' + String(res.stderr).slice(0, 200))
  } catch (err) {
    $.ui.toast('tts-reader: ' + String(err))
    return
  }
  // the player marks the text "render", "play" or "pause" and clears the mark when it is done
  let started = false
  await ignoreSelection($)
  for (let i = 0; i < 7200 && !cut; i++) {
    const now = await playerPhase($)
    if (now) started = true
    else if (started || i > 40) break
    if (now !== (await read($, phase))) await update($, phase, () => now)
    if (now === 'play' || now === 'pause') {
      await update($, tick, n => n + 1)
      await followSelection($)
    }
    await $.clock.sleep(started ? 300 : 150)
  }
}

// Plays the queue in order until it is empty.
async function pump($: EngineInterface) {
  if (pumping) return
  pumping = true
  try {
    for (;;) {
      const next = (await read($, queue))[0]
      if (!next) break
      await update($, queue, q => q.slice(1))
      await update($, current, () => next.id)
      await stopping // a stop still running would kill the next reply's player
      cut = false
      await speakOne($, next.md)
    }
  } finally {
    pumping = false
    await update($, current, () => '')
    await update($, phase, () => '')
  }
}

// Adds replies to the end of the queue, once each.
export async function enqueue($: EngineInterface, mds: string[]) {
  const items: Item[] = mds.filter(m => m.trim()).map(md => ({ id: idOf(md), md }))
  const playing = await read($, current)
  await update($, queue, q => [...q, ...items.filter(it => it.id !== playing && !q.some(x => x.id === it.id))])
  void pump($)
}

// Ends the reply being spoken; the queue goes on with the next one.
async function stopCurrent($: EngineInterface) {
  cut = true
  stopping = runPlayer($, ['stop']).then(
    () => {},
    () => {}
  )
  await stopping
}

// A reply's own button: queue it, take it off the queue, or stop it while it is spoken.
export async function toggleOne($: EngineInterface, md: string) {
  const id = idOf(md)
  if ((await read($, current)) === id) return stopCurrent($)
  if ((await read($, queue)).some(it => it.id === id)) return update($, queue, q => q.filter(it => it.id !== id))
  return enqueue($, [md])
}

// The bar's button: stop everything, or queue the last reply when idle.
export async function toggleAll($: EngineInterface) {
  if ((await read($, current)) || (await read($, queue)).length) {
    await update($, queue, () => [])
    return stopCurrent($)
  }
  return enqueue($, await lastReply($))
}
