"""What the mod runs. The text comes on stdin.

    tts_read.py play [speed]   queue a text to speak (the worker starts if it is not running)
    tts_read.py prep [speed]   render a text ahead, without speaking it
    tts_read.py stop           empty the queue and stop speaking
    tts_read.py log <words>    add a line to ~/.claude/tts_log.txt
    tts_read.py worker         (internal) the process that renders and plays the queue
    tts_read.py render <rate>  (internal) a detached render of one text
"""
import asyncio, sys

from tts import audio, ipc
from tts.render import ensure_rendering, prune, render
from tts.text import MAX_CHARS, clean_text
from tts.worker import enqueue, stop, worker

def render_detached(rate: str):
    # the text is already clean and the rate already a percentage
    prune()
    try:
        mp3 = asyncio.run(render(sys.stdin.read(), rate, own=True))
        if audio.FFMPEG and rate == "+0%":
            for speed in audio.SPEEDS:  # ready before the first click or speed change
                audio.decode(mp3, speed)
    except Exception as err:
        ipc.log(f"render error: {err!r}")

def main(args: list):
    mode = args[0] if args else "play"
    if mode == "log":
        ipc.log(" ".join(args[1:]))
    elif mode == "worker":
        worker()
    elif mode == "stop":
        stop()
    else:
        sys.stdin.reconfigure(encoding="utf-8-sig")
        if mode == "render":
            render_detached(args[1])
            return
        speed = float(args[1]) if len(args) > 1 else 1.0
        # with ffmpeg every text is rendered at x1, so a speed change never needs a new render
        rate = "+0%" if audio.FFMPEG else f"{round(speed * 100 - 100):+d}%"
        text = clean_text(sys.stdin.read())[:MAX_CHARS]
        if text and mode == "prep":
            ensure_rendering(text, rate)
        elif text:
            enqueue(text, rate, speed)

if __name__ == "__main__":
    main(sys.argv[1:])
