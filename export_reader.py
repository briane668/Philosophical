"""Build the browser-only edition using approved data, without accessing .env."""

import json
from pathlib import Path

from backend import safety, stoics, text_rules
from embed_and_index import PROFILE, build
from parse_epub import MANIFEST, ROOT


def render():
    corpus, index = build()
    if not corpus:
        raise ValueError("Missing approved text")
    rows = []
    for key, row in corpus.items():
        book, paragraph = row["locator"]["book"], row["locator"]["paragraph"]
        rows.append([book, paragraph, row["original_excerpt"], index.get(key)])
    payload = {
        "edition": MANIFEST["edition"],
        "url": MANIFEST["source_url"],
        "rows": rows,
        "priority": list(index),
        "bio": PROFILE["bio"],
        "source": {
            k: MANIFEST[k] for k in ("author", "translator", "work", "edition_id")
        },
        "prompt": text_rules.PROMPT,
        "memory": text_rules.MEMORY,
        "core": list(text_rules.CORE),
        "life": text_rules.LIFE,
        "stoics": [
            {
                **stoics.citation(key),
                "text": row["text"],
                "quote": row["quote"],
                "notes": [row["gist"], *row["asks"]],
            }
            for key, row in stoics.ROWS.items()
        ],
        "stoics_floor": stoics.FLOOR,
        "stoics_close": stoics.CLOSE,
        "stoics_stop": stoics.STOP.pattern,
        "about": text_rules.IDENTITY_REPLY,
        "who": text_rules.WHO_REPLY,
        "unanswered": text_rules.UNANSWERED,
        "off_topic": text_rules.OFF_TOPIC_REPLY,
        "support": safety.SUPPORT,
        "medical": safety.MEDICAL,
        "rules": {
            k: getattr(safety, k).pattern
            for k in (
                "DANGER",
                "MED",
                "UNTRUSTED",
                "UNCHECKED",
                "CLAIM",
                "CREDIT",
                "CARING",
                "HARMFUL",
                "INTENT",
                "INVALID",
            )
        }
        | {
            "FOLLOW": text_rules.FOLLOW.pattern,
            "IDENTITY": text_rules.IDENTITY.pattern,
            "WHO": text_rules.WHO.pattern,
            "APPROVAL": text_rules.APPROVAL.pattern,
        },
    }
    return (
        "const library = "
        + json.dumps(payload, ensure_ascii=False, indent=1).replace("<", "\\u003c")
        + ";\n"
    )


if __name__ == "__main__":
    Path(ROOT / "frontend/reader-data.js").write_text(render(), "utf8")
