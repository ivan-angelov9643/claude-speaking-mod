import { atom, read, update } from 'claude-code'
import type { EngineInterface } from 'claude-code'
import { INITIAL } from './state'

const replies = atom({ plugin: 'tts-reader', key: 'replies' } as const, INITIAL.replies)
const summaries = atom({ plugin: 'tts-reader', key: 'summaries' } as const, INITIAL.summaries)

// What a reply is read as: prose as written, each table or diagram as a short summary, code left out.

type Block = { kind: 'table' | 'graphic' | 'code'; text: string }

const BOX = /[─━│┃┌┐└┘├┤┬┴┼═║╔╗╚╝╠╣╦╩╬╭╮╯╰▏▕█▀▄░▒▓]/g
const GRAPHIC_LANGS = ['figure', 'mermaid', 'plantuml', 'dot', 'graphviz', 'chart']
const boxCount = (line: string) => (line.match(BOX) ?? []).length

// A reply as prose and the tables, diagrams and code blocks in it, in order.
function splitBlocks(md: string): (string | Block)[] {
  const lines = md.split('\n')
  const out: (string | Block)[] = []
  let prose: string[] = []
  const flush = () => {
    if (prose.length) out.push(prose.join('\n'))
    prose = []
  }
  const at = (n: number) => lines[n] ?? ''
  for (let i = 0; i < lines.length; i++) {
    const fence = at(i).match(/^\s*(`{3,}|~{3,})\s*([\w-]*)/)
    if (fence) {
      const mark = fence[1] ?? '```'
      let end = i + 1
      while (end < lines.length && !at(end).trim().startsWith(mark)) end++
      flush()
      const kind = GRAPHIC_LANGS.includes((fence[2] ?? '').toLowerCase()) ? 'graphic' : 'code'
      out.push({ kind, text: lines.slice(i + 1, end).join('\n') })
      i = end
      continue
    }
    const isRow = (l: string) => /^\s*\|.*\|\s*$/.test(l)
    // a drawn picture: a line full of box glyphs, then the lines that still carry some
    const isArt = (l: string) => boxCount(l) >= 3
    if (isRow(at(i)) || isArt(at(i))) {
      const kind = isRow(at(i)) ? 'table' : 'graphic'
      const keep = kind === 'table' ? isRow : (l: string) => boxCount(l) >= 1
      let end = i
      while (end + 1 < lines.length && keep(at(end + 1))) end++
      flush()
      out.push({ kind, text: lines.slice(i, end + 1).join('\n') })
      i = end
      continue
    }
    prose.push(at(i))
  }
  flush()
  return out
}

// the same rule as the player's pick_voice in tts/text.py
const isBulgarian = (text: string) => {
  const cyr = (text.match(/[а-яА-Я]/g) ?? []).length
  const lat = (text.match(/[A-Za-z]/g) ?? []).length
  return cyr > 0 && cyr >= 0.25 * (cyr + lat)
}

const inFlight = new Map<string, Promise<string>>()

async function summarize($: EngineInterface, block: Block, bg: boolean): Promise<string> {
  const key = (bg ? 'bg|' : 'en|') + block.text
  const known = (await read($, summaries))[key]
  if (known) return known
  if (!inFlight.has(key)) inFlight.set(key, askHaiku($, block, bg, key))
  return inFlight.get(key)!
}

async function askHaiku($: EngineInterface, block: Block, bg: boolean, key: string): Promise<string> {
  const what = block.kind === 'table' ? (bg ? 'таблица' : 'table') : bg ? 'диаграма' : 'diagram'
  const cue = bg ? `Тук има ${what}, вижте я на екрана.` : `There is a ${what} on screen.`
  const rows = block.text.split('\n').filter(l => l.trim() && !/^[\s|:-]+$/.test(l)).length
  const sentences = rows <= 4 ? 1 : rows <= 12 ? 2 : rows <= 30 ? 3 : 4
  const prompt =
    `This ${block.kind === 'table' ? 'markdown table' : 'diagram (a text picture or mermaid source)'} is part of an answer that is being read aloud. ` +
    `Write at most ${sentences} short spoken sentence${sentences > 1 ? 's' : ''} in ${bg ? 'Bulgarian' : 'English'} that tell the listener what it shows: ` +
    `its purpose, the most important items and the conclusion. Do not read out every number, row or label. ` +
    `Plain sentences only: no markdown, lists or symbols. Start with something like "${bg ? 'Таблицата показва' : 'The table shows'}".\n\n` +
    block.text
  try {
    const r = await $.model.complete({ model: 'haiku', prompt, maxTokens: 300, timeoutMs: 20000 })
    const text = r.isAnswered ? String(r.text).trim() : ''
    if (!text) return cue
    await update($, summaries, all => ({ ...all, [key]: text }))
    return text
  } catch {
    return cue
  } finally {
    inFlight.delete(key)
  }
}

// The text to speak for a reply's markdown.
export async function spokenText($: EngineInterface, md: string): Promise<string> {
  const parts = splitBlocks(md)
  const bg = isBulgarian(parts.filter(p => typeof p === 'string').join(' ') || md)
  const spoken = await Promise.all(
    parts.map(p => (typeof p === 'string' ? p : p.kind === 'code' ? '' : summarize($, p, bg)))
  )
  return spoken.filter(s => s.trim()).join('\n\n')
}

const rawKnown = new Map<string, string>()

// The reply's markdown as the model wrote it: another mod may already have drawn its pictures into `shown`.
export async function rawText($: EngineInterface, shown: string): Promise<string> {
  const known = rawKnown.get(shown)
  if (known) return known
  const raw = await findRaw($, shown)
  if (raw !== shown) rawKnown.set(shown, raw) // a reply still streaming is not in the history yet
  return raw
}

async function findRaw($: EngineInterface, shown: string): Promise<string> {
  const probe = shown
    .split('\n')
    .map(l => l.trim())
    .find(l => l.length > 12 && !boxCount(l) && !l.startsWith('|') && !l.startsWith('`'))
  if (!probe) return shown
  const kept = (await read($, replies)).find(r => r.includes(probe.slice(0, 40)))
  if (kept) return kept
  // tool calls fill the history fast, so look far back
  const rows = await $.session.messages({ last: 3000 })
  if (!Array.isArray(rows)) return shown
  const hit = rows
    .slice()
    .reverse()
    .find(row => row.role === 'assistant' && typeof row.text === 'string' && row.text.includes(probe.slice(0, 40)))
  return hit ? hit.text : shown
}

// Every assistant text since the person's last prompt, tool calls left out.
export async function lastReply($: EngineInterface): Promise<string[]> {
  const rows = await $.session.messages({ last: 300 })
  if (!Array.isArray(rows)) return []
  let start = 0
  rows.forEach((row, i) => {
    if (row.role === 'user' && row.text && !row.toolResults?.length) start = i + 1
  })
  return rows
    .slice(start)
    .filter(row => row.role === 'assistant' && row.text)
    .map(row => row.text)
}
