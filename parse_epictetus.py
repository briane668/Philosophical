"""Rebuild data/epictetus.json from data/epictetus.tsv and two Standard Ebooks clones.

    python parse_epictetus.py <short-works clone> <discourses clone>

The Chinese notes are written by hand. Every quote is cut from the source files.
"""

import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from backend.search import EXCLUDED, OTHERS
from parse_epub import ROOT

XHTML = "{http://www.w3.org/1999/xhtml}"
EPUB = "{http://www.idpf.org/2007/ops}type"
SITE = "https://standardebooks.org/ebooks/epictetus/"


def extract(node):
    result = node.text or ""
    for child in node:
        if child.get(EPUB) != "noteref":
            result += extract(child)
        result += child.tail or ""
    return result


def paragraphs(path, section):
    tree = ET.parse(path).getroot()
    (found,) = [s for s in tree.iter(XHTML + "section") if s.get("id") == section]
    return [" ".join(extract(p).split()) for p in found.iter(XHTML + "p")]


def commit(folder):
    return subprocess.check_output(
        ["git", "-C", folder, "rev-parse", "HEAD"], text=True
    ).strip()


def around(text, start, end):
    """The quote with up to two sentences on each side, leaving out sensitive ones."""
    before = re.findall(r"\S.*?[.!?]”?(?=\s|$)", text[:start])
    after = re.findall(r"\S.*?[.!?]”?(?=\s|$)", text[end:])
    kept = [[], []]
    for side, sentences in enumerate((before[::-1], after)):
        for sentence in sentences[:2]:
            if EXCLUDED.search(sentence) or OTHERS.search(sentence):
                break
            kept[side].append(sentence)
    return " ".join([*kept[0][::-1], text[start:end], *kept[1]])


def build(short, discourses):
    rows = []
    for line in (ROOT / "data/epictetus.tsv").read_text("utf8").splitlines():
        place, first, last, gist, asks = line.split("\t")
        if place[0] == "h":
            chapter = int(place[1:].rstrip("b"))
            texts = paragraphs(
                Path(short, "src/epub/text/the-enchiridion.xhtml"),
                f"the-enchiridion-{chapter}",
            )
            work, label = "手冊", f"第 {chapter} 章"
        else:
            book, chapter = place.split("-")[:2]
            texts = paragraphs(
                Path(discourses, f"src/epub/text/book-{book}.xhtml"),
                f"chapter-{book}-{chapter}",
            )
            work, label = "語錄", f"第 {book} 卷第 {chapter} 章"
        (text,) = [t for t in texts if first in t and last in t[t.index(first) :]]
        start = text.index(first)
        end = text.index(last, start) + len(last)
        quote = text[start:end]
        if len(quote) > 700 or EXCLUDED.search(quote):
            raise ValueError(f"Unsuitable quote: {place}")
        rows.append(
            {
                "id": "epictetus-" + place,
                "work": work,
                "label": label,
                "quote": quote,
                "text": around(text, start, end),
                "gist": gist,
                "asks": asks.split("|"),
            }
        )
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate passage")
    return {
        "author": "Epictetus",
        "translator": "George Long",
        "license": "US public domain per publisher, editorial contributions CC0 1.0. Check local rights outside US.",
        "works": {
            "手冊": {"url": SITE + "short-works/george-long", "commit": commit(short)},
            "語錄": {"url": SITE + "discourses/george-long", "commit": commit(discourses)},
        },
        "rows": rows,
    }


if __name__ == "__main__":
    data = build(*sys.argv[1:3])
    (ROOT / "data/epictetus.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf8"
    )
    print(len(data["rows"]), "passages")
