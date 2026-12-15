"""Local bilingual query expansion and BM25 over approved English sentences."""

import json
import re
import sqlite3

from parse_epub import ROOT

LEXICON = json.loads((ROOT / "data/lexicon.json").read_text("utf8"))
EXCLUDED = re.compile(
    r"death|\bdie[sd]?\b|dead|dying|kill|suicid|depart|quit|life is not|leave life|destroy|violence|slay|wound|sword|poison|hang thyself",
    re.IGNORECASE,
)


class PassageSearch:
    def __init__(self, corpus):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.execute(
            "CREATE VIRTUAL TABLE passages USING fts5(id UNINDEXED, sentence)"
        )
        for key, row in corpus.items():
            for sentence in re.split(r"(?<=[.!?])\s+", row["original_excerpt"]):
                if 40 <= len(sentence) <= 600 and not EXCLUDED.search(sentence):
                    self.db.execute(
                        "INSERT INTO passages VALUES (?, ?)", (key, sentence)
                    )
        self.db.commit()

    def search(self, message):
        terms = set()
        english = set(re.findall("[a-z]+", message.lower()))
        for concepts, expansion in LEXICON.items():
            words = set(expansion.split())
            if any(tag in message for tag in concepts.split()) or words & english:
                terms.update(words)
        if not terms:
            return {}
        query = " OR ".join(sorted(terms))
        rows = self.db.execute(
            "SELECT id, sentence FROM passages WHERE passages MATCH ? ORDER BY rank LIMIT 12",
            (query,),
        )
        evidence = {}
        for key, sentence in rows:
            evidence.setdefault(key, {"quote": sentence, "ai_translation": None})
            if len(evidence) == 3:
                break
        return evidence
