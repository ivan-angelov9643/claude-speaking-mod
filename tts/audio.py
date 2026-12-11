"""Speed without a higher voice: every text is rendered once at x1 and time-stretched with ffmpeg (pitch kept).

The stretched speech is played through waveOut (player.py), which swaps speeds at an exact sample; MCI hides its
output-buffer lag, so swapping two MCI files echoed or skipped up to ~200 ms.
Set STRETCH = False to go back to the old way: render at the chosen speed, change it live by playing faster.
"""
import array, os, shutil, subprocess

from . import ipc

STRETCH = True
SPEEDS = (1, 1.25, 1.5)  # decoded right after a render, so a click or a live speed change is instant
RATE = 24000  # the voices' sample rate; ffmpeg resamples anything else

def find_ffmpeg():
    local = os.environ.get("LOCALAPPDATA", "")
    for exe in (shutil.which("ffmpeg"), os.path.join(local, "Microsoft", "WinGet", "Links", "ffmpeg.exe"),
                os.path.join(ipc.ROOT, "ffmpeg.exe")):
        if exe and os.path.exists(exe):
            return exe
    return None

FFMPEG = find_ffmpeg() if STRETCH else None  # without ffmpeg the old way is used

def decode(mp3: str, speed: float):
    # the speech of an x1 mp3 at `speed` as 16-bit mono samples, or None when ffmpeg fails; kept beside the mp3
    raw = mp3[:-4] + f".x{speed:g}.pcm"
    if not os.path.exists(raw):
        tempo = ["-filter:a", f"atempo={speed}"] if speed != 1 else []
        res = subprocess.run([FFMPEG, "-v", "error", "-i", mp3, *tempo, "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"],
                             creationflags=ipc.NO_WINDOW, capture_output=True, timeout=120)
        if res.returncode != 0 or not res.stdout:
            ipc.log(f"ffmpeg failed: {res.stderr.decode(errors='replace')[:200]}")
            return None
        tmp = raw + f".{os.getpid()}.part"
        with open(tmp, "wb") as f:
            f.write(res.stdout)
        os.replace(tmp, raw)
    samples = array.array("h")
    with open(raw, "rb") as f:
        data = f.read()
    samples.frombytes(data[: len(data) // 2 * 2])
    return samples
