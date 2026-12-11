"""The queue of texts to speak and the one worker process that renders and plays them in order."""
import asyncio, json, os, subprocess, sys, time

from . import ipc
from .player import play
from .render import ensure_rendering, cache_path, render

IDLE_EXIT_S = 4  # the worker exits after this long with nothing queued; the next text starts a new one

def worker_pid():
    # the worker's pid while it still runs
    try:
        with open(ipc.PID) as f:
            pid = int(f.read().strip())
        return pid if ipc.alive(pid) else None
    except (OSError, ValueError):
        return None

def enqueue(text: str, rate: str, speed: float):
    os.makedirs(ipc.QUEUE, exist_ok=True)
    with open(os.path.join(ipc.QUEUE, f"{time.time_ns()}.json"), "w", encoding="utf-8") as f:
        json.dump({"text": text, "rate": rate, "speed": speed}, f)
    # rendering starts now, in parallel with whatever is playing; its lock stops the worker rendering it too
    state = ensure_rendering(text, rate)
    ipc.log(f"enqueue {os.path.basename(cache_path(text, rate))[:6]} {state} rate={rate} {text[:50]!r}")
    if worker_pid() is None:
        subprocess.Popen([sys.executable, ipc.CLI, "worker"], creationflags=ipc.DETACHED, close_fds=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def worker():
    with open(ipc.PID, "w") as f:
        f.write(str(os.getpid()))
    idle = 0.0
    try:
        while idle < IDLE_EXIT_S:
            items = sorted(i for i in os.listdir(ipc.QUEUE) if i.endswith(".json")) if os.path.isdir(ipc.QUEUE) else []
            if not items:
                time.sleep(0.5)
                idle += 0.5
                continue
            idle = 0.0
            path = os.path.join(ipc.QUEUE, items[0])
            try:
                with open(path, encoding="utf-8") as f:
                    job = json.load(f)
                os.remove(path)
                ipc.set_state("render")
                mp3 = asyncio.run(render(job["text"], job["rate"]))
                ipc.set_state("play")
                play(mp3, job.get("speed", 1.0))
                ipc.set_state("")  # tells the mod this text is done, without waiting for the worker to exit
            except Exception as err:
                ipc.log(f"worker error: {err!r}")
                ipc.remove(path)
    finally:
        ipc.set_state("")
        ipc.remove(ipc.PID)

def stop():
    # empties the queue and ends the worker, and with it the text being spoken
    ipc.set_state("")
    for name in os.listdir(ipc.QUEUE) if os.path.isdir(ipc.QUEUE) else []:
        os.remove(os.path.join(ipc.QUEUE, name))
    pid = worker_pid()
    if pid:
        ipc.kill(pid)
    ipc.remove(ipc.PID)
