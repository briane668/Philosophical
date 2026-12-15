import json
import xml.etree.ElementTree as ET
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
EPUB_PATH = ROOT / "marcus-aurelius_meditations_george-long.epub"
MANIFEST = json.loads((ROOT / "data/source_manifest.json").read_text("utf8"))


def extract(node):
    # Preserve punctuation immediately following note markers.
    result = node.text or ""
    for child in node:
        if child.get("role") != "doc-noteref":
            result += extract(child)
        result += child.tail or ""
    return result


def parse(meta=MANIFEST):
    if (
        meta != MANIFEST
        or meta.get("approved") is not True
        or sha256(EPUB_PATH.read_bytes()).hexdigest() != meta["sha256"]
    ):
        raise ValueError("Unapproved edition or unexpected EPUB hash")
    with ZipFile(EPUB_PATH) as archive:
        opf = ET.fromstring(archive.read("epub/content.opf"))
        if opf.findtext(".//{*}identifier") != meta["source_url"] or not meta[
            "source_url"
        ].startswith("https://standardebooks.org/"):
            raise ValueError("Edition URL mismatch")
        for book in range(1, 13):
            root = ET.fromstring(archive.read(f"epub/text/book-{book}.xhtml"))
            paragraphs = root.findall(f".//{{*}}section[@id='book-{book}']//{{*}}p")
            if not paragraphs:
                raise ValueError("Missing book")
            for number, p in enumerate(paragraphs, 1):
                text = " ".join(extract(p).split())
                key = f"{meta['edition_id']}-{book}-{number}"
                yield {
                    "chunk_id": key,
                    "evidence_id": key,
                    "locator": {"book": book, "paragraph": number},
                    "original_excerpt": text,
                    "content_hash": sha256(text.encode()).hexdigest(),
                }


if __name__ == "__main__":
    print(len(list(parse())), "paragraphs")
