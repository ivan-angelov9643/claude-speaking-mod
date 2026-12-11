"""Run with: python -m unittest discover -s tests (from the mod folder)."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tts import ipc, text

class CleanText(unittest.TestCase):
    def test_code_and_markup_are_dropped(self):
        self.assertEqual(text.clean_text("**Done**: see `x`\n```py\nprint(1)\n```"), "Done : see x")

    def test_joined_words_are_split(self):
        self.assertEqual(text.clean_text("HTTPServer camelCase v2"), "HTTP Server camel Case v 2")

    def test_kebab_case_and_bulgarian_endings(self):
        self.assertEqual(text.clean_text("Some-Strange-name layout-а"), "Some Strange name layout а")

    def test_links_keep_their_label(self):
        self.assertEqual(text.clean_text("[the docs](https://x.y/z)"), "the docs")

class PickVoice(unittest.TestCase):
    def test_cyrillic_share_decides(self):
        self.assertEqual(text.pick_voice("Това е file.cpp"), "bg")
        self.assertEqual(text.pick_voice("This is a long English text with one дума"), "en")

class SplitChunks(unittest.TestCase):
    def test_whole_sentences_up_to_the_limit(self):
        chunks = text.split_chunks("One. Two. Three.", limit=9)
        self.assertEqual(chunks, ["One. Two.", "Three."])

class SentenceStart(unittest.TestCase):
    SENTENCES = [[0, "Hello there."], [1500, "Pick a sentence."], [4000, "Hello there."]]

    def test_selection_inside_a_sentence(self):
        self.assertEqual(text.sentence_start(self.SENTENCES, "a sentence", 0), 1500)

    def test_repeated_sentence_resolves_to_the_nearest(self):
        self.assertEqual(text.sentence_start(self.SENTENCES, "hello", 3500), 4000)
        self.assertEqual(text.sentence_start(self.SENTENCES, "hello", 500), 0)

    def test_unknown_or_empty_selection(self):
        self.assertIsNone(text.sentence_start(self.SENTENCES, "nowhere", 0))
        self.assertIsNone(text.sentence_start(self.SENTENCES, "", 0))

class WriteWhole(unittest.TestCase):
    def test_replaces_the_file_and_leaves_no_temp(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "tts_pos")
            ipc.write_whole(path, "1,2")
            ipc.write_whole(path, "3,4")
            with open(path) as f:
                self.assertEqual(f.read(), "3,4")
            self.assertEqual(os.listdir(d), ["tts_pos"])

if __name__ == "__main__":
    unittest.main()
