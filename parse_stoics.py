"""Rebuild data/epictetus.json and data/seneca.json from Standard Ebooks clones.

    python parse_stoics.py <Epictetus short works> <Epictetus discourses> <Seneca letters>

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
SITE = "https://standardebooks.org/ebooks/"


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


def find(place, folders):
    """Work, label and paragraphs of one place such as h5, 2-13-2 or 13-3."""
    text = "src/epub/text"
    if place[0] == "h":
        chapter = place[1:].rstrip("b")
        path = Path(folders["手冊"], text, "the-enchiridion.xhtml")
        return "手冊", f"第 {chapter} 章", paragraphs(path, f"the-enchiridion-{chapter}")
    if "語錄" in folders:
        book, chapter = place.split("-")[:2]
        path = Path(folders["語錄"], text, f"book-{book}.xhtml")
        label = f"第 {book} 卷第 {chapter} 章"
        return "語錄", label, paragraphs(path, f"chapter-{book}-{chapter}")
    letter = place.split("-")[0]
    path = Path(folders["道德書簡"], text, f"letter-{letter}.xhtml")
    return "道德書簡", f"第 {letter} 封信", paragraphs(path, f"letter-{letter}")


def build(name, author, translator, folders, pages):
    rows = []
    for line in (ROOT / f"data/{name}.tsv").read_text("utf8").splitlines():
        place, first, last, gist, asks = line.split("\t")
        work, label, texts = find(place, folders)
        (text,) = [t for t in texts if first in t and last in t[t.index(first) :]]
        start = text.index(first)
        end = text.index(last, start) + len(last)
        quote = text[start:end]
        if len(quote) > 700 or EXCLUDED.search(quote):
            raise ValueError(f"Unsuitable quote: {place}")
        rows.append(
            {
                "id": f"{name}-{place}",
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
    data = {
        "author": author,
        "translator": translator,
        "license": "US public domain per publisher, editorial contributions CC0 1.0. Check local rights outside US.",
        "works": {
            work: {"url": SITE + pages[work], "commit": commit(folder)}
            for work, folder in folders.items()
        },
        "rows": rows,
    }
    (ROOT / f"data/{name}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf8"
    )
    print(author, len(rows), "passages")


if __name__ == "__main__":
    short, discourses, letters = sys.argv[1:]
    build(
        "epictetus",
        "愛比克泰德",
        "George Long",
        {"手冊": short, "語錄": discourses},
        {
            "手冊": "epictetus/short-works/george-long",
            "語錄": "epictetus/discourses/george-long",
        },
    )
    build(
        "seneca",
        "塞內卡",
        "Richard M. Gummere",
        {"道德書簡": letters},
        {"道德書簡": "seneca/moral-letters-to-lucilius/richard-m-gummere"},
    )
