"""Text to speak: markdown cleaned for the voices, which voice it needs, render chunks, and sentence lookup."""
import bisect, re

try:
    from wordninja import split as split_words  # optional: pip install wordninja
except ImportError:
    split_words = None

MAX_CHARS = 6000  # a longer text is cut, so one reply never takes minutes to render

def clean_text(text: str) -> str:
    text = re.sub(r"```[\s\S]*?```", " ", text)
    text = text.replace("`", "")
    # joined words are spelled letter by letter: split camelCase, acronyms (HTTPServer) and letter-digit runs
    text = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])", " ", text)
    # an English word with a Bulgarian ending (Marker-ът, layout-а) is spelled letter by letter: drop the hyphen
    text = re.sub(r"(?<=[A-Za-z0-9])[-‐–]+(?=[а-яА-Я])", " ", text)
    # kebab-case (Some-Strange-filename) is spelled out too
    text = re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", " ", text)
    if split_words:
        # run-together lowercase (contextualobjectivemonitor) has no mark where a word ends: split by word frequency
        text = re.sub(r"\b[a-z]{10,}\b", lambda m: " ".join(split_words(m.group())), text)
    text = re.sub(r"[─━│┃┌┐└┘├┤┬┴┼═║╔╗╚╝╠╣╦╩╬╭╮╯╰▏▕█▀▄░▒▓]", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[#*_~>|]", " ", text)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{2,}", "\n", text)).strip()

def pick_voice(text: str) -> str:
    # one voice for the whole text: Bulgarian when a quarter or more of the letters are Cyrillic
    cyr = len(re.findall(r"[а-яА-Я]", text))
    lat = len(re.findall(r"[A-Za-z]", text))
    return "bg" if cyr and cyr >= 0.25 * (cyr + lat) else "en"

def split_chunks(text: str, limit: int = 200) -> list:
    # whole sentences up to `limit` characters, rendered in parallel
    chunks, cur = [], ""
    for sentence in re.split(r"(?<=[.!?…])\s+|\n", text):
        if cur and len(cur) + len(sentence) + 1 > limit:
            chunks.append(cur)
            cur = ""
        cur = (cur + " " + sentence).strip()
    return chunks + [cur] if cur else chunks

def sentence_start(sentences: list, selected: str, near_ms: int):
    # the start (x1 ms) of the sentence the selected text is in; among several, the one nearest `near_ms`.
    # `sentences` is [[start ms, text], ...] as the render saved it.
    flat = lambda t: re.sub(r"\W+", "", clean_text(t).lower())
    joined, begins = "", []
    for _, t in sentences:
        begins.append(len(joined))
        joined += flat(t)
    sel = flat(selected)
    for size in (40, 15):  # a long selection may run past text that is not spoken; its start is enough
        needle = sel[:size]
        hits = [m.start() for m in re.finditer(re.escape(needle), joined)] if needle else []
        if hits:
            starts = [sentences[bisect.bisect_right(begins, h) - 1][0] for h in hits]
            return min(starts, key=lambda ms: abs(ms - near_ms))
    return None
