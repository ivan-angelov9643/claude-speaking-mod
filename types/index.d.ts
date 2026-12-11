declare module 'claude-code' {
  interface PluginState {
    'tts-reader': { queue: { id: string; md: string }[]; current: string; speedPick: number; isAuto: boolean; phase: string; tick: number; summaries: Record<string, string>; replies: string[] }
  }
}
export type Contract = { isReading: boolean }
