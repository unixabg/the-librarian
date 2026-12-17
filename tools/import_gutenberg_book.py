#!/usr/bin/env python3
"""Turn a Project Gutenberg plain-text book that is divided into "BOOK I", "BOOK II"... (or
"CHAPTER I"...) into one shelf file, each paragraph tagged with a reference like
[Confessions, Book I, para. 1].

    curl -L -o confessions.txt https://www.gutenberg.org/cache/epub/3296/pg3296.txt
    python3 tools/import_gutenberg_book.py confessions.txt shelf/fathers/augustine-confessions.md \
        --title "Confessions (Augustine, tr. E. B. Pusey)" --ref Confessions --ebook 3296
"""
import argparse
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from librarian import provenance  # noqa: E402

ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def roman(s):
    total, prev = 0, 0
    for ch in reversed(s):
        v = ROMAN[ch]
        total += -v if v < prev else v
        prev = max(prev, v)
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source"); ap.add_argument("out_file")
    ap.add_argument("--title", required=True); ap.add_argument("--ref", required=True)
    ap.add_argument("--ebook", required=True); ap.add_argument("--heading", default=r"BOOK|CHAPTER")
    ap.add_argument("--reviewed-by", default="")
    args = ap.parse_args()

    text = Path(args.source).read_text(encoding="utf-8-sig")
    text = text[text.index("*** START"):text.index("*** END")]
    text = text[text.index("\n") + 1:]
    head = re.compile(rf"^\s*(?:{args.heading})\s+([IVXLC]+)\.?\s*$", re.M)
    parts = list(head.finditer(text))
    out = []
    for k, m in enumerate(parts):
        num = roman(m.group(1))
        chunk = text[m.end(): parts[k + 1].start() if k + 1 < len(parts) else len(text)]
        out.append(f"# {args.ref} {m.group(1)}")
        paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", chunk) if len(p.split()) > 8]
        word = m.group(0).split()[0].title()
        out += [f"[{args.ref}, {word} {m.group(1)}, para. {i}] {p}" for i, p in enumerate(paras, 1)]
    meta = provenance.Meta(
        title=args.title, source=f"Project Gutenberg ebook #{args.ebook}",
        source_url=f"https://www.gutenberg.org/ebooks/{args.ebook}", license="Public domain (US)",
        review_status="reviewed" if args.reviewed_by else "unreviewed", reviewed_by=args.reviewed_by,
        reviewed_on=dt.date.today().isoformat() if args.reviewed_by else "", freshness="evergreen")
    Path(args.out_file).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_file).write_text(provenance.render(meta, "\n\n".join(out)), encoding="utf-8")
    print(f"Wrote {len(parts)} parts, {sum(1 for l in out if l.startswith('['))} paragraphs to {args.out_file}")


if __name__ == "__main__":
    main()
