// The mod's session values (typed in types/index.d.ts). Each module makes its own atom of the ones it uses, as
// `atom({ plugin: 'tts-reader', key } as const, INITIAL[key])`: `claude plugin validate` follows a read or update only
// to an atom made in the same file.

export type Item = { id: string; md: string }

export const SPEEDS = ['1', '1.25', '1.5']

export const INITIAL = {
  // the replies waiting to be spoken, and the id of the one being prepared or spoken now
  queue: [] as Item[],
  current: '',
  // what the player is doing, as the mod last saw it: "render", "play", "pause" or ""
  phase: '',
  // bumped while speaking, so the timeline redraws, also after a seek while paused
  tick: 0,
  // an index into SPEEDS
  speedPick: 1,
  isAuto: false,
  // one summary per table or diagram, so the background render and a later click speak the same text
  summaries: {} as Record<string, string>,
  // the session's last replies as the model wrote them, newest first, so a click on an old one speaks what was pre-rendered
  replies: [] as string[],
}
