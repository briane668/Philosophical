"""Build the browser-only edition using approved data, without accessing .env."""

import json
from pathlib import Path

from embed_and_index import build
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
    }
    return (
        "const library = "
        + json.dumps(payload, ensure_ascii=False, indent=1).replace("<", "\\u003c")
        + ";\n"
    )


if __name__ == "__main__":
    Path(ROOT / "frontend/reader-data.js").write_text(render(), "utf8")
