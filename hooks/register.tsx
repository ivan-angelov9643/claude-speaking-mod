import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'
import { bar, icon } from './bar'
import { runPlayer } from './player'
import { enqueue, idOf, pickedSpeed, toggleOne } from './queue'
import { rawText, spokenText } from './spoken'
import { INITIAL } from './state'

const current = atom({ plugin: 'tts-reader', key: 'current' } as const, INITIAL.current)
const isAuto = atom({ plugin: 'tts-reader', key: 'isAuto' } as const, INITIAL.isAuto)
const phase = atom({ plugin: 'tts-reader', key: 'phase' } as const, INITIAL.phase)
const queue = atom({ plugin: 'tts-reader', key: 'queue' } as const, INITIAL.queue)
const replies = atom({ plugin: 'tts-reader', key: 'replies' } as const, INITIAL.replies)

export const register: Register = on => {
  on('turn.step', async function* ($, e, next) {
    // collect the streamed text too: the finished step's `answer` came back empty for some steps
    const stream = next(e)
    let streamed = ''
    let piece = await stream.next()
    while (!piece.done) {
      if (piece.value.kind === 'text') streamed += piece.value.text
      yield piece.value
      piece = await stream.next()
    }
    const step = piece.value
    const spoken = (step.answer || streamed).trim()
    void runPlayer($, ['log', `step ${e.index} agent=${e.agentId ?? '-'} len=${step.answer.length}/${streamed.length} auto=${await read($, isAuto)}`]).catch(() => {})
    if (!e.agentId && spoken) {
      await update($, replies, all => [spoken, ...all].slice(0, 60))
      // render the audio now, even when queued behind a long reply, so it starts at once when its turn comes
      const speed = await pickedSpeed($)
      void spokenText($, spoken)
        .then(text => runPlayer($, ['prep', speed], text))
        .catch(() => {})
      if (await read($, isAuto)) void enqueue($, [spoken])
    }
    return step
  })

  // a 🔊 under every reply: speak it, take it off the queue, or stop it
  on('ui.render', { component: 'AssistantMessage' }, async ($, e, next) => {
    if (!e.props.text.trim()) return next(e)
    const { Box, Button } = $.ui.resolve(e)
    const playing = await read($, current)
    const waiting = await read($, queue)
    const now = await read($, phase)
    const text = e.props.text
    // looked up only while something is queued, since finding the raw text can read the history
    const id = playing || waiting.length ? idOf(await rawText($, text)) : ''
    const isPlaying = id !== '' && id === playing
    const isBusy = isPlaying || waiting.some(it => it.id === id)
    return (
      <Box flexDirection="column">
        {await next(e)}
        <Button plain key={'tts-' + text.length + text.slice(0, 16)} label={icon(isBusy, isPlaying ? now : '')} onPress={async () => toggleOne($, await rawText($, text))} />
      </Box>
    )
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    return bar($, $.ui.resolve(e), e.props.bodyColumns)
  })
}
