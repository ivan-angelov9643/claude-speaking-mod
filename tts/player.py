"""Playing an mp3 while following the mod's buttons: waveOut with stretched speeds, or MCI without ffmpeg."""
import array, ctypes, os, threading, time
from ctypes import POINTER, byref, c_uint, c_void_p, sizeof
from ctypes.wintypes import DWORD, WORD

from . import audio, ipc
from .render import load_sentences
from .text import sentence_start

FADE_MS = 10  # the crossfade at a speed swap: the same speech from two stretched copies, so it can be short
SKIP_MS = 5000  # what back and fwd move, in speech
END_MARGIN_MS = 200  # a seek lands at least this far before the end, so it still plays

def play(mp3: str, speed: float = 1.0):
    if audio.FFMPEG and _play_pcm(mp3, speed):
        return
    _play_mci(mp3, speed)

def _jump_target(mp3: str, now_ms: int):
    # where "jump" goes: the start of the sentence holding the selected text, or None
    return sentence_start(load_sentences(mp3), ipc.read_selection(), now_ms)

class _Format(ctypes.Structure):  # WAVEFORMATEX
    _fields_ = [("tag", WORD), ("channels", WORD), ("rate", DWORD), ("bytes_per_sec", DWORD),
                ("align", WORD), ("bits", WORD), ("extra", WORD)]

class _Header(ctypes.Structure):  # WAVEHDR
    _fields_ = [("data", c_void_p), ("size", DWORD), ("recorded", DWORD), ("user", c_void_p),
                ("flags", DWORD), ("loops", DWORD), ("next", c_void_p), ("reserved", c_void_p)]

class _Time(ctypes.Structure):  # MMTIME, read as samples
    _pack_ = 1
    _fields_ = [("type", c_uint), ("samples", c_uint), ("pad", c_uint)]

WHDR_DONE = 1
TIME_SAMPLES = 2

def _winmm():
    wm = ctypes.windll.winmm
    wm.waveOutOpen.argtypes = [POINTER(c_void_p), c_uint, POINTER(_Format), c_void_p, c_void_p, DWORD]
    for fn in ("PrepareHeader", "UnprepareHeader", "Write"):
        getattr(wm, "waveOut" + fn).argtypes = [c_void_p, POINTER(_Header), c_uint]
    for fn in ("Pause", "Restart", "Reset", "Close"):
        getattr(wm, "waveOut" + fn).argtypes = [c_void_p]
    wm.waveOutGetPosition.argtypes = [c_void_p, POINTER(_Time), c_uint]
    return wm

def _play_pcm(mp3: str, speed: float) -> bool:
    # plays through waveOut at `speed`; False when it could not start (the MCI player takes over)
    rate = audio.RATE
    ipc.log(f"play start {os.path.basename(mp3)[:6]} x{speed:g} pcm")
    # each speed's samples: None while decoding, [] when the decode failed
    pcm = {speed: audio.decode(mp3, speed)}
    if not pcm[speed]:
        return False
    wm = _winmm()
    hwo = c_void_p()
    fmt = _Format(1, 1, rate, rate * 2, 2, 16, 0)
    if wm.waveOutOpen(byref(hwo), 0xFFFFFFFF, byref(fmt), None, None, 0):
        ipc.log("waveOut open failed")
        return False
    block = rate * 30 // 1000  # one 30 ms buffer; four are queued, so a swap is heard within ~120 ms
    bufs = [(_Header(), ctypes.create_string_buffer(block * 2)) for _ in range(4)]
    for hdr, buf in bufs:
        hdr.data, hdr.size = ctypes.addressof(buf), block * 2
        wm.waveOutPrepareHeader(hwo, byref(hdr), sizeof(_Header))
    cur, idx, want = speed, 0, speed  # the speed being queued, its next sample, and the speed asked for
    sent = 0  # samples queued since the last reset
    where = []  # (samples queued before this block, speed, first sample in that speed's copy), for the position
    fade = rate * FADE_MS // 1000
    paused = False

    def ensure(sp: float):
        if sp not in pcm:
            pcm[sp] = None
            def work():
                pcm[sp] = audio.decode(mp3, sp) or []
            threading.Thread(target=work, daemon=True).start()

    def fill(hdr, buf):
        nonlocal cur, idx, sent
        out = pcm[cur][idx: idx + block]
        if want != cur and pcm.get(want):
            # the swap: the old copy fades out while the new one, at the same speech point, fades in
            new_idx = round(idx * cur / want)
            old, new = pcm[cur][idx: idx + fade], pcm[want][new_idx: new_idx + fade]
            n = min(len(old), len(new))
            out = array.array("h", [round((old[i] * (n - i) + new[i] * i) / n) for i in range(n)])
            out.extend(pcm[want][new_idx + n: new_idx + block])
            cur, idx = want, new_idx
        where.append((sent, cur, idx))
        del where[:-12]
        idx += len(out)
        if len(out) < block:
            out.extend([0] * (block - len(out)))
        ctypes.memmove(buf, out.tobytes(), block * 2)
        sent += block
        wm.waveOutWrite(hwo, byref(hdr), sizeof(_Header))

    def queue_all():
        for hdr, buf in bufs:
            fill(hdr, buf)

    def speech_ms() -> int:
        # the speech time (x1 ms) being heard now, from the samples the device has really played
        t = _Time(TIME_SAMPLES)
        wm.waveOutGetPosition(hwo, byref(t), sizeof(_Time))
        entry = next((w for w in reversed(where) if w[0] <= t.samples), where[0])
        return round((entry[2] + t.samples - entry[0]) * entry[1] * 1000 / rate)

    def total_ms() -> int:
        return round(len(pcm[cur]) * cur * 1000 / rate)

    def seek_to(ms: int):
        nonlocal idx, sent
        ms = max(0, min(total_ms() - END_MARGIN_MS, ms))
        wm.waveOutReset(hwo)  # marks every queued buffer done and zeroes the position
        idx = max(0, min(len(pcm[cur]) - 1, round(ms / cur * rate / 1000)))
        sent = 0
        where.clear()
        queue_all()
        if paused:
            wm.waveOutPause(hwo)

    for sp in audio.SPEEDS:
        ensure(sp)
    ipc.remove(ipc.CMD)  # a button pressed while idle must not hit the next text
    queue_all()
    last_write, last_cmd = 0.0, 0.0
    while True:
        for hdr, buf in bufs:
            if hdr.flags & WHDR_DONE and not (idx >= len(pcm[cur]) and want == cur):  # more to play
                fill(hdr, buf)
        if pcm.get(want) == []:
            want = cur  # that speed failed to decode: stay
        if time.time() - last_write > 0.3:
            last_write = time.time()
            ipc.write_position(min(speech_ms(), total_ms()), total_ms())
        if time.time() - last_cmd > 0.1:
            last_cmd = time.time()
            cmd = ipc.take_command()
            if cmd == "pause":
                paused = not paused
                wm.waveOutPause(hwo) if paused else wm.waveOutRestart(hwo)
                ipc.set_state("pause" if paused else "play")
            elif cmd in ("back", "fwd"):  # in speech, whatever the speed
                seek_to(speech_ms() + (SKIP_MS if cmd == "fwd" else -SKIP_MS))
            elif cmd.startswith("seek "):  # a click on the mod's timeline, in x1 speech ms
                seek_to(int(cmd.split()[1]))
            elif cmd == "jump":
                ms = _jump_target(mp3, speech_ms())
                if ms is not None:
                    seek_to(ms)
            elif cmd.startswith("speed "):  # x1000
                want = int(cmd.split()[1]) / 1000
                ensure(want)
                last_write = 0.0  # draw the bar at the new speed at once
        if not paused and idx >= len(pcm[cur]) and want == cur and all(h.flags & WHDR_DONE for h, _ in bufs):
            break
        time.sleep(0.01)
    wm.waveOutReset(hwo)
    for hdr, _ in bufs:
        wm.waveOutUnprepareHeader(hwo, byref(hdr), sizeof(_Header))
    wm.waveOutClose(hwo)
    ipc.remove(ipc.POS)
    ipc.log(f"play end   {os.path.basename(mp3)[:6]}")
    return True

def _play_mci(mp3: str, speed: float):
    # without ffmpeg: the mp3 was rendered at `speed`, and a live speed change plays it faster, so the pitch rises
    ipc.log(f"play start {os.path.basename(mp3)[:6]} x{speed:g}")
    mci = ctypes.windll.winmm.mciSendStringW
    def run(cmd: str) -> int:
        code = mci(cmd, None, 0, None)
        if code:
            buf = ctypes.create_unicode_buffer(256)
            ctypes.windll.winmm.mciGetErrorStringW(code, buf, 256)
            ipc.log(f"mci '{cmd.split()[0]}' failed {code}: {buf.value}")
        return code
    def ask(cmd: str) -> str:
        buf = ctypes.create_unicode_buffer(64)
        mci(cmd, buf, 64, None)
        return buf.value
    al = "tts"
    mci(f"close {al}", None, 0, None)  # a stale one; not open is fine
    if run(f'open "{mp3}" type mpegvideo alias {al}'):
        return
    run(f"set {al} time format milliseconds")
    length = int(ask(f"status {al} length") or 0)
    base = speed  # the speed the file itself holds: one file ms is `base` speech ms
    now_ms = lambda: round(int(ask(f"status {al} position") or 0) * base)
    def seek_to(ms: int):
        run(f"seek {al} to {max(0, min(length - END_MARGIN_MS, round(ms / base)))}")
        if not paused:
            run(f"play {al}")
    run(f"play {al}")
    paused = False
    ipc.remove(ipc.CMD)  # a button pressed while idle must not hit the next text
    last_write = 0.0
    while True:
        if time.time() - last_write > 0.3:
            last_write = time.time()
            ipc.write_position(now_ms(), round(length * base))
        cmd = ipc.take_command()
        if cmd == "pause":
            paused = not paused
            run(f"pause {al}" if paused else f"play {al}")
            ipc.set_state("pause" if paused else "play")
        elif cmd in ("back", "fwd"):
            seek_to(now_ms() + (SKIP_MS if cmd == "fwd" else -SKIP_MS))
        elif cmd.startswith("speed "):
            run(f"set {al} speed {round(int(cmd.split()[1]) / base)}")
            last_write = 0.0
        elif cmd.startswith("seek "):
            seek_to(int(cmd.split()[1]))
        elif cmd == "jump":
            ms = _jump_target(mp3, now_ms())
            if ms is not None:
                seek_to(ms)
        elif not paused and ask(f"status {al} mode") == "stopped":
            break
        time.sleep(0.1)
    mci(f"close {al}", None, 0, None)
    ipc.remove(ipc.POS)
    ipc.log(f"play end   {os.path.basename(mp3)[:6]}")
