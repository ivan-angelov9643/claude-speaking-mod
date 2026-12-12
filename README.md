# tts-reader

A Claude Code mod that reads replies aloud with Microsoft Edge's online voices (Bulgarian or English,
picked from the text). It puts a 🔊 under each reply and a transport bar above the prompt:

```
🔊 auto [ x1 x1.25 x1.5 ] ◄◄ ❚❚ ►► ▰▰▰▰▱▱▱▱ 0:03/0:06
```

Speed changes live without changing pitch, the timeline is clickable, and selecting text in a reply
while it plays jumps to that sentence. Windows only. Install steps: [SETUP.md](SETUP.md).

## Install

In Claude Code, run:

```
/plugin marketplace add ivan-angelov9643/claude-speaking-mod
/plugin install tts-reader@claude-speaking-mod
```

Then install the Python packages and restart Claude Code (see [SETUP.md](SETUP.md)):

```powershell
python -m pip install edge-tts wordninja
```

## Layout

The mod (TypeScript, run by Claude Code) draws the UI and keeps the queue. It starts the player
(Python) and talks to it through files in `~/.claude`.

| File | What it holds |
| --- | --- |
| `hooks/register.tsx` | The hooks: collects replies, the 🔊 under each reply, the bar row |
| `hooks/bar.tsx` | The bar above the prompt |
| `hooks/queue.ts` | The queue of replies, one spoken at a time |
| `hooks/spoken.ts` | What a reply is read as (tables and diagrams summarized by Haiku, code skipped) |
| `hooks/player.ts` | Starting `tts_read.py`, and reading and writing the shared files |
| `hooks/state.ts` | Speeds and the initial session values (types in `types/index.d.ts`) |
| `tts_read.py` | The player's command line: `play`, `prep`, `stop`, `log` |
| `tts/text.py` | Markdown cleanup for the voices, voice choice, sentence lookup |
| `tts/render.py` | edge-tts rendering, the cache and its sentence times |
| `tts/audio.py` | ffmpeg time-stretched copies per speed |
| `tts/player.py` | Playback through waveOut (or MCI without ffmpeg) |
| `tts/worker.py` | The queue process that renders and plays texts in order |
| `tts/ipc.py` | The shared files and process helpers |

Shared files in `~/.claude`: `tts_cmd` (a button press, mod to player), `tts_pos` (position and
length in x1 ms), `tts_state` (`render`, `play`, `pause` or empty), `tts_sel` (the selected text),
`tts_pid`, `tts_queue/`, `tts_cache/`, `tts_log.txt`. The player writes `tts_pos` and `tts_state`
whole (temp file then rename), so the mod never reads a half-written file.

Each hooks file declares the atoms it uses: `claude plugin validate` follows a state read only to an
atom made in the same file. A function that gets `$` from another file must be a `function`
declaration, not an arrow.

## Checks

```powershell
python -m unittest discover -s tests          # the player's text and file helpers
claude plugin test .                          # the bar
claude plugin validate .
npx -y -p typescript@5.6.3 tsc -p . --noEmit
```

After a change, restart Claude Code to load the mod. The player's worker exits a few seconds after
the queue is empty, so the next reply uses the new Python code.
