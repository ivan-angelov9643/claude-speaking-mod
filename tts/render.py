"""Rendering text to an mp3 with edge-tts, and the cache that keeps it (with its sentence times) for 5 hours."""
import asyncio, hashlib, json, os, subprocess, sys, time

from . import ipc
from .text import pick_voice, split_chunks

VOICES = {"bg": "bg-BG-BorislavNeural", "en": "en-US-AndrewNeural"}
MP3_BYTES_PER_MS = 6  # the voices' mp3 is 48 kbit/s

def cache_path(text: str, rate: str) -> str:
    key = hashlib.sha1(f"v3|{rate}|{text}".encode("utf-8")).hexdigest()
    return os.path.join(ipc.CACHE, key + ".mp3")

def sentences_path(mp3: str) -> str:
    return mp3[:-4] + ".sent.json"

def load_sentences(mp3: str) -> list:
    # [[start ms, text], ...]; empty for a text rendered before sentence times were kept
    try:
        with open(sentences_path(mp3), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []

def fresh_lock(lock: str) -> bool:
    # the lock holds the rendering pid; an empty one was just made for a render that is still starting
    try:
        with open(lock) as f:
            pid = f.read().strip()
    except OSError:
        return False
    if pid:
        return ipc.alive(int(pid))
    return time.time() - os.path.getmtime(lock) < 15

def ensure_rendering(text: str, rate: str) -> str:
    # starts a detached render unless the text is cached or already rendering: "hit", "wait" or "miss"
    mp3 = cache_path(text, rate)
    state = "hit" if os.path.exists(mp3) else "wait" if fresh_lock(mp3 + ".lock") else "miss"
    if state == "miss":
        os.makedirs(ipc.CACHE, exist_ok=True)
        open(mp3 + ".lock", "w").close()
        p = subprocess.Popen([sys.executable, ipc.CLI, "render", rate], creationflags=ipc.DETACHED, close_fds=True,
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        p.stdin.write(text.encode("utf-8"))
        p.stdin.close()
    return state

async def synthesize(text: str, rate: str, out: str) -> list:
    # same voice for every chunk, so the joined mp3 has no voice switch; chunks render in parallel and are retried.
    # Returns [start ms, sentence] of the joined audio, for jumping to a sentence.
    import edge_tts  # slow to import: only the rendering processes pay for it
    voice = VOICES[pick_voice(text)]
    gate = asyncio.Semaphore(4)  # too many parallel requests stall the service
    async def stream(chunk: str, part: str) -> list:
        starts = []
        with open(part, "wb") as f:
            async for item in edge_tts.Communicate(chunk, voice, rate=rate).stream():
                if item["type"] == "audio":
                    f.write(item["data"])
                elif item["type"] == "SentenceBoundary":
                    starts.append((item["offset"] // 10000, item["text"]))  # 100 ns units
        return starts
    async def one(i: int, chunk: str):
        part = f"{out}.{i}"
        async with gate:
            for attempt in range(3):
                try:
                    return part, await asyncio.wait_for(stream(chunk, part), 20)
                except Exception as err:
                    ipc.log(f"chunk {i} attempt {attempt} failed: {err!r}")
                    if attempt == 2:
                        raise
    results = await asyncio.gather(*(one(i, c) for i, c in enumerate(split_chunks(text))))
    sentences, begin = [], 0.0
    with open(out, "wb") as f:
        for part, starts in results:
            sentences += [[round(begin + ms), t] for ms, t in starts]
            with open(part, "rb") as g:
                data = g.read()
            f.write(data)
            begin += len(data) / MP3_BYTES_PER_MS
            os.remove(part)
    return sentences

async def render(text: str, rate: str, own: bool = False) -> str:
    # the cached mp3 of `text`, rendered now if needed; `own` is the detached render that holds the lock
    mp3 = cache_path(text, rate)
    lock = mp3 + ".lock"
    # another process is rendering this very text: wait for it instead of rendering twice
    while not own and not os.path.exists(mp3) and fresh_lock(lock):
        await asyncio.sleep(0.2)
    if os.path.exists(mp3):
        if own:
            ipc.remove(lock)
        return mp3
    os.makedirs(ipc.CACHE, exist_ok=True)
    ipc.log(f"render start {os.path.basename(mp3)[:6]} rate={rate} {text[:50]!r}")
    with open(lock, "w") as f:
        f.write(str(os.getpid()))
    tmp = mp3 + f".{os.getpid()}.part"
    try:
        sentences = await synthesize(text, rate, tmp)
        with open(sentences_path(mp3), "w", encoding="utf-8") as f:
            json.dump(sentences, f, ensure_ascii=False)
        os.replace(tmp, mp3)  # last, so a cached mp3 always has its sentence times
        ipc.log(f"render done  {os.path.basename(mp3)[:6]}")
    finally:
        ipc.remove(lock)
        ipc.remove(tmp)
    return mp3

def prune(hours: int = 5):
    if os.path.isdir(ipc.CACHE):
        for name in os.listdir(ipc.CACHE):
            full = os.path.join(ipc.CACHE, name)
            if time.time() - os.path.getmtime(full) > hours * 3600:
                os.remove(full)
