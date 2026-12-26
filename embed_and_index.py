"""Build the local bilingual reading index; no external vector service required."""

import json

from parse_epub import MANIFEST, ROOT, parse

PROFILE = json.loads((ROOT / "data/marcus.json").read_text("utf8"))


def build(profile=PROFILE):
    if (
        MANIFEST["work_id"] not in profile["allowed_work_ids"]
        or MANIFEST["author_id"] != profile["id"]
    ):
        return {}, {}
    corpus = {p["chunk_id"]: p for p in parse()}
    index = {}
    for line in (ROOT / "data/readings.tsv").read_text("utf8").splitlines():
        location, tags, translation, support, view, question = line.split("\t")
        key = MANIFEST["edition_id"] + "-" + location
        text = corpus[key]["original_excerpt"]
        # Expose only the selected sentence(s) in dialogue.
        quote = text.split(". ")[0] + ("." if ". " in text else "")
        if location == "8-1":
            quote = text[text.index("throw away") : text.index("Observe then")].strip()
        elif location in ("4-3", "7-60"):
            quote = ". ".join(text.split(". ")[:2]).rstrip(".") + "."
        elif location == "12-20":
            quote = text.split(" For")[0]
        elif location == "8-34":
            quote = text.split("; and no one")[0]
        if not quote or quote not in text:
            raise ValueError(key)
        index[key] = {
            "tags": tags.split(),
            "ai_translation": translation,
            "support": support,
            "view": view,
            "question": question,
            "quote": quote,
        }
    for line in (ROOT / "data/practice.tsv").read_text("utf8").splitlines():
        location, title, example, objection, exercise, reflect = line.split("\t")
        item = index[MANIFEST["edition_id"] + "-" + location]
        if "practice" in item:
            raise ValueError("Duplicate practice")
        item["practice"] = {
            "title": title,
            "example": example,
            "objection": objection,
            "exercise": exercise,
            "reflect": reflect,
        }
    if not all("practice" in item for item in index.values()):
        raise ValueError("Missing practice")
    for line in (ROOT / "data/challenges.tsv").read_text("utf8").splitlines():
        location, question = line.split("\t")
        index[MANIFEST["edition_id"] + "-" + location]["challenge"] = question
    if not all(item.get("challenge") for item in index.values()):
        raise ValueError("Missing challenge")
    lenses = json.loads((ROOT / "data/inquiry.json").read_text("utf8"))
    for priority, (location, lens) in enumerate(lenses.items()):
        index[MANIFEST["edition_id"] + "-" + location]["inquiry"] = {
            **lens,
            "priority": priority,
        }
    return corpus, index


if __name__ == "__main__":
    corpus, index = build()
    path = ROOT / "data/processed/index.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps([corpus, index], ensure_ascii=False), "utf8")
    print(len(corpus), "paragraphs,", len(index), "annotated readings")
