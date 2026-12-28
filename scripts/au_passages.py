"""Turn AU's knowledge documents into short passages that a new fact card can quote (`HAANJI_SOURCES`).

    uv run --with python-docx python scripts/au_passages.py "<folder with the .docx files>" data/private/au_passages.json

The result holds AU's own text: it stays out of git, like the documents. The rate sheet is left out on purpose: its rates and
fees are already cards, checked by hand.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

LONGEST = 900


def blocks(path: Path):
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    doc = Document(str(path))
    for el in doc.element.body.iterchildren():
        if el.tag.endswith("}p"):
            yield Paragraph(el, doc).text
        elif el.tag.endswith("}tbl"):
            for row in Table(el, doc).rows:
                cells = []
                for cell in row.cells:                       # a merged cell is listed once for each column it covers
                    text = " ".join(cell.text.split())
                    if text and text not in cells[-1:]:
                        cells.append(text)
                yield " | ".join(cells)


def passages(folder: Path) -> list[dict]:
    out = []
    for path in sorted(folder.glob("*.docx")):
        part = ""
        texts = [t for t in (re.sub(r"\s+", " ", b).strip() for b in blocks(path)) if t]
        for text in [*texts, None]:
            if part and (text is None or len(part) + len(text) > LONGEST):
                out.append({"id": f"p{len(out) + 1}", "doc": path.stem, "text": part})
                part = ""
            part = f"{part}\n{text}".strip() if text else part
    return out


if __name__ == "__main__":
    found = passages(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(found), "passages,", sum(len(p["text"]) for p in found), "characters")
