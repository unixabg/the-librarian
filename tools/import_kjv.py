#!/usr/bin/env python3
"""Example importer (one of many possible collections): Project Gutenberg's King James Version (ebook #10, plain text) into shelf files,
one per book of the Bible, each verse tagged with its OSIS reference like [Rom.8.28].

    curl -L -o kjv.txt https://www.gutenberg.org/cache/epub/10/pg10.txt
    python3 tools/import_kjv.py kjv.txt shelf/scripture/kjv --reviewed-by "Your Name"
"""
import argparse
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from librarian import provenance  # noqa: E402
from librarian.schemes.bible import BOOKS  # noqa: E402

VERSE_SPLIT = re.compile(r"(?:^|\s)(\d+):(\d+)\s+")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("out_dir")
    ap.add_argument("--reviewed-by", default="")
    args = ap.parse_args()

    lines = Path(args.source).read_text(encoding="utf-8-sig").splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith("*** START"))
    end = next(i for i, l in enumerate(lines) if l.startswith("*** END"))
    lines = lines[start + 1:end]
    # The table of contents lists the 66 book titles in order; the body repeats them as headings.
    toc = [l.strip() for l in lines[:120] if l.strip() and "Testament" not in l]
    toc = toc[:66]
    assert len(toc) == 66, f"expected 66 book titles, found {len(toc)}"
    titles = {t: i for i, t in enumerate(toc)}

    # The body starts at the second appearance of the first book's title.
    first = [i for i, l in enumerate(lines) if l.strip() == toc[0]]
    body_start = first[1]
    texts, current = {}, None
    for line in lines[body_start:]:
        s = line.strip()
        if s in titles and (current is None or titles[s] == current + 1):
            current = titles[s]
            texts[current] = []
        elif current is not None and s:
            texts[current].append(s)
    # Verses may start mid-line ("...years: 1:15 And let them..."), so split on the markers.
    books = {}
    for i, chunks in texts.items():
        joined = " ".join(chunks)
        pieces = VERSE_SPLIT.split(joined)
        books[i] = [[f"{BOOKS[i][0]}.{pieces[k]}.{pieces[k + 1]}", pieces[k + 2].strip()]
                    for k in range(1, len(pieces) - 2, 3)]

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    total = 0
    for i, verses in books.items():
        code, name = BOOKS[i]
        meta = provenance.Meta(
            title=f"{name} (King James Version)", source="Project Gutenberg ebook #10",
            source_url="https://www.gutenberg.org/ebooks/10", license="Public domain (US)",
            review_status="reviewed" if args.reviewed_by else "unreviewed",
            reviewed_by=args.reviewed_by, reviewed_on=dt.date.today().isoformat() if args.reviewed_by else "",
            freshness="evergreen", author="human")
        body = f"# {name}\n\n" + "\n\n".join(f"[{ref}] {' '.join(text.split())}" for ref, text in verses)
        (out / f"{i + 1:02d}-{code}.md").write_text(provenance.render(meta, body), encoding="utf-8")
        total += len(verses)
    print(f"Wrote {len(books)} books, {total} verses to {out}")


if __name__ == "__main__":
    main()
