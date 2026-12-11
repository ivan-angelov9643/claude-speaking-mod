"""What the player shares with the mod: files in ~/.claude that the mod polls and writes, and process checks."""
import ctypes, os, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the mod's folder
CLI = os.path.join(ROOT, "tts_read.py")  # what detached renders and the worker run

HOME = os.path.expanduser("~/.claude")
STATE = os.path.join(HOME, "tts_state")  # "render", "play", "pause" or empty, for the mod's icons
POS = os.path.join(HOME, "tts_pos")  # "position,length" in x1 speech ms, for the mod's timeline
CMD = os.path.join(HOME, "tts_cmd")  # one button press: pause, back, fwd, seek <ms>, speed <x1000>, jump
SEL = os.path.join(HOME, "tts_sel")  # the text selected with the mouse, for "jump"
PID = os.path.join(HOME, "tts_pid")  # the worker's pid
QUEUE = os.path.join(HOME, "tts_queue")  # texts waiting to be spoken, one json file each
CACHE = os.path.join(HOME, "tts_cache")  # mp3s, their sentence times and their decoded speeds
LOG = os.path.join(HOME, "tts_log.txt")

NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW
DETACHED = 0x00000008 | NO_WINDOW  # DETACHED_PROCESS: outlives the mod call that started it

def log(msg: str):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S ") + msg + "\n")

def write_whole(path: str, text: str):
    # the mod polls these files: a file written in place is empty for a moment, which made its bar flash away.
    # Written beside it and renamed, a reader sees the old or the new text, never none.
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        f.write(text)
    for _ in range(5):
        try:
            os.replace(tmp, path)
            return
        except OSError:
            time.sleep(0.01)  # the mod has the file open this instant
    os.remove(tmp)
    raise OSError(path)

def set_state(value: str):
    try:
        write_whole(STATE, value)
    except OSError:
        with open(STATE, "w") as f:
            f.write(value)

def write_position(pos_ms: int, len_ms: int):
    try:
        write_whole(POS, f"{pos_ms},{len_ms}")
    except OSError:
        pass  # the mod is reading it right now; the next tick writes it

def remove(path: str):
    if os.path.exists(path):
        os.remove(path)

def take_command() -> str:
    # the button press the mod left, once; "" when there is none
    if not os.path.exists(CMD):
        return ""
    try:
        with open(CMD) as f:
            cmd = f.read().strip()
        os.remove(CMD)
        return cmd
    except OSError:
        return ""  # the mod is writing it: the next look takes it

def read_selection() -> str:
    try:
        with open(SEL, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""

def alive(pid: int) -> bool:
    # checked without spawning tasklist
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    code = ctypes.c_ulong()
    k32.GetExitCodeProcess(h, ctypes.byref(code))
    k32.CloseHandle(h)
    return code.value == 259  # STILL_ACTIVE

def kill(pid: int):
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x0001, False, pid)  # PROCESS_TERMINATE
    if h:
        k32.TerminateProcess(h, 1)
        k32.CloseHandle(h)
