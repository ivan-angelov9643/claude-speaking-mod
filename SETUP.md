# tts-reader setup (for Claude to follow)

A read-aloud mod for Claude Code: a 🔊 button under each answer and above the prompt, with an
auto mode and x1 / x1.25 / x1.5 speeds. Bulgarian or English voice, picked from the text.
Windows only. This file is read on demand; follow it step by step and tell the user what you did.

## 1. Put the folder in place
The folder holding this file must be `%USERPROFILE%\.claude\mods\tts-reader` (it holds
`.claude-plugin/`, `hooks/`, `types/`, `tts/` and `tts_read.py`). If it is somewhere else, copy the whole
folder there. No file in it needs editing: paths come from the user's home folder.

## 2. Python
- Needs Python 3.9+ installed for the current user (python.org installer, default options). The mod
  looks in `%LOCALAPPDATA%\Programs\Python\Python3xx\python.exe`, then plain `python` on PATH.
- Check with `python -c "import sys; print(sys.executable)"`. If it says Python was not found or
  opens the Microsoft Store, that is the Store stub: have the user install Python from python.org.
- A Python in another place (all-users install, custom folder) works in the terminal if it is on
  PATH, but the desktop app will not find it. Tell the user; do not guess a path.

## 3. Install the speech library
```powershell
python -m pip install edge-tts wordninja
```

`wordninja` is optional: it splits run-together names (contextualobjectivemonitor) into words.

## 3b. Optional: ffmpeg, for speed changes that keep the voice's pitch
- Without it the speed is rendered into the voice and a live change plays the audio faster, so the
  pitch rises. With it, every text is rendered once at x1, ffmpeg makes a stretched copy per speed
  (`.x1.25.pcm` beside the mp3 in the cache), and they are played through Windows waveOut, which swaps
  speeds at an exact sample (no jump, no echo; MCI could not do that).
- Install: `winget install Gyan.FFmpeg` (or put `ffmpeg.exe` in the mod folder). Found by itself.
- To go back to the old way: set `STRETCH = False` at the top of `tts/audio.py`, or remove ffmpeg.

## 3c. Jump to a sentence
- While a reply is spoken, select text in it with the mouse (double-click a word, triple-click a line, or drag):
  the player jumps to the sentence that holds it (the nearest one if the text repeats). No button.
- Needs fullscreen mode (that is where the app sees a mouse selection). A selection made before the reply
  started is ignored, and selecting the very same text again right after does nothing until the selection
  changes. Sentence times are saved beside each new render (`.sent.json`); a reply rendered before that
  has none, and the selection is ignored.

## 4. Check it
```powershell
claude plugin validate "$env:USERPROFILE\.claude\mods\tts-reader"
```
Warnings about an icon, README or the plugin directory are fine; errors are not.
Optional audio test: `"Hello" | python "$env:USERPROFILE\.claude\mods\tts-reader\tts_read.py" play 1`
should be heard within a few seconds (needs internet: the voices are Microsoft Edge's online ones).

## 5. Load it
Tell the user to restart Claude Code (terminal) and the Claude desktop app, or start a new session.
Then 🔊 should appear above the prompt. If a click shows a toast with an error, report it as is.

## Limits to mention
- Windows only (uses the Windows audio API).
- Voices are fixed to Bulgarian (Borislav) and English (Andrew); other languages are read by the
  English voice. Changing them means editing `VOICES` in `tts/render.py`.
- Tables and diagrams (markdown tables, mermaid, figure blocks, drawn box art) are not read out:
  each is replaced by a 1-4 sentence summary from Haiku, which counts toward the session's cost.
  If that call fails, a short "there is a table on screen" cue is spoken instead. Code is skipped.
- Audio, cache and logs live in `~/.claude`: `tts_cache/` (pruned after 5 h), `tts_log.txt`.
