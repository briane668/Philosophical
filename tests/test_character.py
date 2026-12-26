import re
import unittest
from pathlib import Path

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
        self.assertEqual(len(rows), 17)
        for section, quote in rows:
            with self.subTest(section=section, quote=quote):
                self.assertIn(quote, passages[section])


if __name__ == "__main__":
    unittest.main()
