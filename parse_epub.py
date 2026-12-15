import json
import re
from pathlib import Path

import ebooklib
from ebooklib import epub
from bs4 import BeautifulSoup


EPUB_PATH = Path(__file__).parent / "marcus-aurelius_meditations_george-long.epub"
OUTPUT_PATH = Path(__file__).parent / "meditations_chunks.json"

# Target chunk size in words; overlap in words
CHUNK_SIZE = 150
CHUNK_OVERLAP = 30


def extract_text_from_item(item) -> str:
    soup = BeautifulSoup(item.get_content().decode("utf-8"), "html.parser")
    # Remove footnotes / superscripts that add noise
    for tag in soup.find_all(["sup", "aside"]):
        tag.decompose()
    return soup.get_text(separator=" ", strip=True)


def detect_book_chapter(text: str) -> tuple[int | None, int | None]:
    """Return (book_num, chapter_num) if the text looks like a heading."""
    # e.g. "BOOK I" or "BOOK THE FIRST"
    book_match = re.match(
        r"^BOOK\s+(THE\s+\w+|\w+)\b", text.strip(), re.IGNORECASE
    )
    if book_match:
        raw = book_match.group(1).upper()
        roman = {
            "I": 1, "II": 2, "III": 3, "IV": 4, "V": 5,
            "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10,
            "XI": 11, "XII": 12,
            "FIRST": 1, "SECOND": 2, "THIRD": 3, "FOURTH": 4,
            "FIFTH": 5, "SIXTH": 6, "SEVENTH": 7, "EIGHTH": 8,
            "NINTH": 9, "TENTH": 10, "ELEVENTH": 11, "TWELFTH": 12,
        }
        return roman.get(raw), None
    return None, None


def split_into_chunks(text: str, size: int, overlap: int) -> list[str]:
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        end = start + size
        chunks.append(" ".join(words[start:end]))
        start += size - overlap
    return [c for c in chunks if c.strip()]


def parse_epub() -> list[dict]:
    book = epub.read_epub(str(EPUB_PATH))
    chunks = []
    chunk_id = 0
    current_book = None

    for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        raw_text = extract_text_from_item(item)
        if not raw_text.strip():
            continue

        # Check if this spine item is a book-level heading
        first_line = raw_text.strip().splitlines()[0] if raw_text.strip() else ""
        book_num, _ = detect_book_chapter(first_line)
        if book_num is not None:
            current_book = book_num

        # Split paragraphs then chunk
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", raw_text) if p.strip()]

        # Try to detect meditations-style numbered sections like "1." or "§1"
        section_texts: list[tuple[int | None, str]] = []
        section_num = None
        buffer: list[str] = []

        for para in paragraphs:
            sec_match = re.match(r"^(?:§\s*)?(\d+)\.\s*(.*)", para, re.DOTALL)
            if sec_match:
                if buffer:
                    section_texts.append((section_num, " ".join(buffer)))
                    buffer = []
                section_num = int(sec_match.group(1))
                rest = sec_match.group(2).strip()
                if rest:
                    buffer.append(rest)
            else:
                buffer.append(para)

        if buffer:
            section_texts.append((section_num, " ".join(buffer)))

        for sec_num, text in section_texts:
            text = re.sub(r"\s+", " ", text).strip()
            if len(text.split()) < 10:
                continue
            for chunk_text in split_into_chunks(text, CHUNK_SIZE, CHUNK_OVERLAP):
                chunks.append({
                    "id": chunk_id,
                    "book": current_book,
                    "section": sec_num,
                    "text": chunk_text,
                    "source": "Marcus Aurelius, Meditations (tr. George Long)",
                })
                chunk_id += 1

    return chunks


def main():
    print(f"Parsing {EPUB_PATH.name} ...")
    chunks = parse_epub()
    print(f"Total chunks: {len(chunks)}")

    # Quick sanity preview
    for c in chunks[:3]:
        print(f"\n--- chunk {c['id']} | book={c['book']} sec={c['section']} ---")
        print(c["text"][:200])

    OUTPUT_PATH.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
