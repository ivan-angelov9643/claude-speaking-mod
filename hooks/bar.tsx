import { atom, read, update } from 'claude-code'
import type { EngineInterface } from 'claude-code'
import { playerPhase, position, transport } from './player'
import { pickSpeed, toggleAll } from './queue'
import { INITIAL, SPEEDS } from './state'

const current = atom({ plugin: 'tts-reader', key: 'current' } as const, INITIAL.current)
const isAuto = atom({ plugin: 'tts-reader', key: 'isAuto' } as const, INITIAL.isAuto)
const queue = atom({ plugin: 'tts-reader', key: 'queue' } as const, INITIAL.queue)
const speedPick = atom({ plugin: 'tts-reader', key: 'speedPick' } as const, INITIAL.speedPick)
const tick = atom({ plugin: 'tts-reader', key: 'tick' } as const, INITIAL.tick)

// The row above the prompt: 🔊 auto [ x1 x1.25 x1.5 ] ◄◄ ❚❚ ►► ▰▰▰▱ 0:03/0:06

type Ui = ReturnType<EngineInterface['ui']['resolve']>

const ACCENT = '#6cb6ff'

const clock = (ms: number) => Math.floor(ms / 60000) + ':' + String(Math.floor(ms / 1000) % 60).padStart(2, '0')

// Terminal cells a label takes: emoji such as 🔊 take two.
const cells = (s: string) => [...s].reduce((n, ch) => n + (/[\u{1F300}-\u{1FAFF}⏩-⏪]/u.test(ch) ? 2 : 1), 0)

// … while queued or being prepared, ■ while speaking, 🔊 when idle.
export const icon = (isBusy: boolean, now: string) =>
  ' ' + (!isBusy ? '🔊' : now === 'play' || now === 'pause' ? '■' : '…') + ' '

export async function bar($: EngineInterface, { Box, Button, Text }: Ui, columns: number) {
  const isBusy = (await read($, current)) !== '' || (await read($, queue)).length > 0
  const index = await read($, speedPick)
  const auto = await read($, isAuto)
  await read($, tick) // subscribes this row to the timeline's updates
  const now = await playerPhase($)
  const active = now === 'play' || now === 'pause'
  // text glyphs, not emoji, so they take the row's colour
  const buttons: [cmd: string, label: string][] = [
    ['back', ' ◄◄'],
    ['pause', now === 'pause' ? ' ► ' : ' ❚❚ '],
    ['fwd', '►► '],
  ]
  const at = await position($, active)
  // the bar takes the row's free width, less a 4-cell margin; a pause or a longer clock does not move it
  const used =
    cells(icon(isBusy, now)) + 4 + 3 + SPEEDS.reduce((n, v) => n + 2 + v.length, -1) + 3 +
    cells(buttons.map(b => b[1]).join('')) + (at ? 2 + 2 * clock(at.len).length : 0) + 4
  const width = Math.max(10, columns - used)
  const filled = at ? Math.max(0, Math.min(width, Math.round((width * at.pos) / at.len))) : 0

  return (
    <Box>
      <Button plain key="tts" label={icon(isBusy, now)} onPress={() => toggleAll($)} />
      <Button plain dimColor={!auto} key="auto" onPress={() => update($, isAuto, v => !v)}>
        {auto ? <Text bold color={ACCENT}>auto</Text> : 'auto'}
      </Button>
      <Text dimColor> [ </Text>
      {SPEEDS.map((v, i) => (
        <Box key={'sp' + v}>
          {i > 0 ? <Text> </Text> : null}
          <Button plain dimColor={i !== index} key={'speed' + v} onPress={() => pickSpeed($, i)}>
            {i === index ? <Text bold color={ACCENT}>{'x' + v}</Text> : 'x' + v}
          </Button>
        </Box>
      ))}
      <Text dimColor> ] </Text>
      {buttons.map(([cmd, label]) => (
        <Button plain dimColor={!active} key={'tp-' + cmd} onPress={() => transport($, cmd)}>
          {label}
        </Button>
      ))}
      {/* each cell of the bar is a button that seeks to its point of the recording */}
      {at
        ? Array.from({ length: width }, (_, i) => (
            <Button plain key={'seek' + i} onPress={() => transport($, 'seek ' + Math.floor((i * at.len) / width))}>
              <Text color={ACCENT}>{i < filled ? '▰' : '▱'}</Text>
            </Button>
          ))
        : null}
      {at ? <Text color={ACCENT}>{' ' + clock(at.pos) + '/' + clock(at.len)}</Text> : null}
    </Box>
  )
}
