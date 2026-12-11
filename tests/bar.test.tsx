import { expect, test } from 'claude-code/testing'

const BAR = {
  plugin: 'tts-reader',
  surface: 'terminal',
  component: 'AbovePrompt',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 10,
    bodyColumns: 100,
    scroll: { offset: 0, bodyRows: 20 },
    view: {},
  },
} as const

// A picked option is drawn as its own bold Text; the others are plain button labels.
test('auto toggles', async $ => {
  const ui = await $.ui.mount(BAR)
  expect(await ui.find({ type: 'Text', text: 'auto' })).toBeUndefined()
  await ui.press({ key: 'auto' })
  expect(await ui.find({ type: 'Text', text: 'auto' })).toBeDefined()
  await ui.unmount()
})

test('a speed button picks that speed', async $ => {
  const ui = await $.ui.mount(BAR)
  expect(await ui.find({ type: 'Text', text: 'x1.25' })).toBeDefined()
  await ui.press({ key: 'speed1.5' })
  expect(await ui.find({ type: 'Text', text: 'x1.5' })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: 'x1.25' })).toBeUndefined()
  await ui.unmount()
})

test('nothing playing draws no timeline', async $ => {
  const ui = await $.ui.mount(BAR)
  expect(await ui.find({ key: 'seek0' })).toBeUndefined()
  await ui.unmount()
})
