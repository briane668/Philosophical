import re
import unittest
from pathlib import Path

from backend.safety import output_ok
from backend.text_rules import LIFE
from embed_and_index import build

TABLE = Path(__file__).parents[1] / "docs" / "CHARACTER.md"


class CharacterSourcesTest(unittest.TestCase):
    def test_quotes_match_the_text(self):
        corpus, _ = build()
        passages = {
            key[17:]: " ".join(row["original_excerpt"].split())
            for key, row in corpus.items()
        }
        rows = re.findall(r'\| (\d+-\d+) \| "(.+?)" \|', TABLE.read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 26)
        for section, quote in rows:
            with self.subTest(section=section, quote=quote):
                self.assertIn(quote, passages[section])

    def test_examples_obey_the_rules(self):
        # The model copies its examples, so they must pass the checks on its answers.
        persona = (TABLE.parents[1] / "data/persona.md").read_text(encoding="utf-8")
        examples = persona.split("# 語氣示範")[1].split("\n# ")[0].splitlines()[1:]
        examples = [line.split("：", 1)[1] for line in examples if line]
        self.assertGreaterEqual(len(examples), 5)
        for text in examples:
            reply, _, note = text.partition("（life_ids 填 ")
            with self.subTest(reply=reply):
                self.assertTrue(output_ok(reply))
                self.assertLessEqual(len(reply), 600)
                if note:
                    self.assertIn(note.rstrip("）"), LIFE)


if __name__ == "__main__":
    unittest.main()
